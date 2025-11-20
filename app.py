import streamlit as st
import os
import cv2
import pandas as pd
from scenedetect import VideoManager, SceneManager
from scenedetect.detectors import ContentDetector
from PIL import Image
import io

# --- 设置页面基本信息 ---
st.set_page_config(page_title="AI 视频分镜助手", layout="wide")

# --- 标题和侧边栏 ---
st.title("🎬 AI 视频分镜分析 & 提示词生成器")
st.markdown("上传视频 -> 自动切分镜 -> 生成 Nano Banana (画面) 和 VEO 3 (动态) 提示词 -> 导出 Excel")

with st.sidebar:
    st.header("设置")
    # 这里让用户输入 OpenAI Key，如果没有 Key，我们可以用模拟数据演示
    openai_api_key = st.text_input("OpenAI API Key (可选)", type="password", help="如果不填，将使用模拟生成的假文字演示功能。")
    language = st.radio("界面语言 / Language", ["中文", "English"])

# --- 辅助函数：模拟或真实调用 AI ---
def analyze_frame_with_ai(image, api_key):
    """
    如果有 Key，调用 GPT-4o 分析图片。
    如果没有 Key，返回模拟的假数据供测试。
    """
    if not api_key:
        return "模拟提示词：赛博朋克风格街道，霓虹灯，高分辨率，Nano Banana 风格...", "模拟提示词：镜头缓慢向前推进，平滑运动，符合 VEO 3 物理动态..."
    
    # --- 这里是真实的 AI 调用逻辑 (需要你花钱买 OpenAI Key) ---
    try:
        from openai import OpenAI
        import base64
        
        client = OpenAI(api_key=api_key)
        
        # 将图片转为 Base64
        buffered = io.BytesIO()
        image.save(buffered, format="JPEG")
        img_str = base64.b64encode(buffered.getvalue()).decode()

        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "user", 
                    "content": [
                        {"type": "text", "text": "Please analyze this movie frame. 1. Provide a detailed static image prompt for 'Nano Banana' AI (style, lighting, composition). 2. Provide a video motion prompt for 'VEO 3' (camera movement, subject action). Return format: 'Image Prompt: [content] | Video Prompt: [content]'"},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_str}"}}
                    ]
                }
            ]
        )
        content = response.choices[0].message.content
        # 简单分割一下返回结果
        parts = content.split("|")
        img_p = parts[0].replace("Image Prompt:", "").strip() if len(parts) > 0 else content
        vid_p = parts[1].replace("Video Prompt:", "").strip() if len(parts) > 1 else "No motion detected"
        return img_p, vid_p

    except Exception as e:
        return f"AI 调用出错: {str(e)}", "请检查 API Key"

# --- 核心逻辑：视频处理 ---
def process_video(video_path, api_key):
    video_manager = VideoManager([video_path])
    scene_manager = SceneManager()
    scene_manager.add_detector(ContentDetector(threshold=27.0)) # threshold 越小越敏感
    video_manager.start()
    scene_manager.detect_scenes(frame_source=video_manager)
    scene_list = scene_manager.get_scene_list()
    
    cap = cv2.VideoCapture(video_path)
    results = []
    
    # 创建进度条
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    total_scenes = len(scene_list)
    
    for i, scene in enumerate(scene_list):
        start, end = scene
        mid_frame_num = (start.get_frames() + end.get_frames()) // 2
        
        cap.set(cv2.CAP_PROP_POS_FRAMES, mid_frame_num)
        ret, frame = cap.read()
        
        if ret:
            # 转换颜色格式 BGR -> RGB
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(frame_rgb)
            
            # AI 分析
            status_text.text(f"正在分析第 {i+1}/{total_scenes} 个分镜...")
            img_prompt, vid_prompt = analyze_frame_with_ai(pil_img, api_key)
            
            # 保存数据
            results.append({
                "分镜号": i + 1,
                "开始时间": start.get_timecode(),
                "结束时间": end.get_timecode(),
                "关键帧预览": pil_img, # 存图片对象用于展示
                "Nano Banana 画面提示词": img_prompt,
                "VEO 3 动态提示词": vid_prompt
            })
        
        progress_bar.progress((i + 1) / total_scenes)
            
    cap.release()
    video_manager.release()
    status_text.text("分析完成！请在下方编辑。")
    return results

# --- 界面交互 ---

uploaded_file = st.file_uploader("拖入视频文件 (建议 < 50MB)", type=["mp4", "mov", "avi"])

if uploaded_file is not None:
    # 保存临时文件
    tfile = open("temp_video.mp4", "wb")
    tfile.write(uploaded_file.read())
    
    if st.button("开始智能分析"):
        with st.spinner('AI 正在疯狂看片中，请稍候...'):
            scenes_data = process_video("temp_video.mp4", openai_api_key)
            st.session_state['data'] = scenes_data # 存入缓存，防止刷新丢失

# --- 显示编辑区域 ---
if 'data' in st.session_state:
    st.divider()
    st.subheader("📝 分镜编辑台")
    
    # 转换数据格式以适配 DataEditor (图片无法直接在 Editor 显示，需特殊处理)
    # 我们把图片单独拿出来显示，文字部分用表格编辑
    
    edited_rows = []
    
    for idx, row in enumerate(st.session_state['data']):
        col1, col2 = st.columns([1, 3])
        
        with col1:
            st.image(row['关键帧预览'], caption=f"分镜 {row['分镜号']}", use_container_width=True)
            st.caption(f"{row['开始时间']} - {row['结束时间']}")
        
        with col2:
            # 这里允许用户修改
            new_img_prompt = st.text_area(
                "Nano Banana 画面提示词", 
                value=row['Nano Banana 画面提示词'], 
                key=f"img_{idx}",
                height=70
            )
            new_vid_prompt = st.text_area(
                "VEO 3 动态提示词", 
                value=row['VEO 3 动态提示词'], 
                key=f"vid_{idx}",
                height=70
            )
            
            # 更新缓存数据
            st.session_state['data'][idx]['Nano Banana 画面提示词'] = new_img_prompt
            st.session_state['data'][idx]['VEO 3 动态提示词'] = new_vid_prompt
        
        st.divider()

    # --- 导出 Excel ---
    st.subheader("📤 导出结果")
    
    # 准备导出用的 DataFrame (去掉图片对象，只留文字)
    export_list = []
    for row in st.session_state['data']:
        export_list.append({
            "Scene ID": row['分镜号'],
            "Start Time": row['开始时间'],
            "End Time": row['结束时间'],
            "Nano Banana Prompt": row['Nano Banana 画面提示词'],
            "VEO 3 Video Prompt": row['VEO 3 动态提示词']
        })
    
    df = pd.DataFrame(export_list)
    
    # 将 DF 转为 Excel 字节流
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Storyboard')
    processed_data = output.getvalue()

    st.download_button(
        label="下载 Excel 分镜表 (.xlsx)",
        data=processed_data,
        file_name="my_ai_storyboard.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    if st.button("重置所有修改"):
        del st.session_state['data']
        st.rerun()