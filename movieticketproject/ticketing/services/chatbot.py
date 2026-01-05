import google.generativeai as genai

model = genai.GenerativeModel("gemini-1.5-flash")


def chatbot_reply(user_message: str) -> str:
    # Prompt hệ thống để định hướng chatbot
    system_prompt = (
        "Bạn là chatbot tư vấn bán vé xem phim. "
        "Trả lời ngắn gọn, thân thiện. "
        "Nếu khách hỏi về phim/suất chiếu, hãy gợi ý họ kiểm tra lịch chiếu."
    )

    response = model.generate_content(
        [system_prompt, user_message]
    )
    return response.text if response and response.text else "Xin lỗi, tôi chưa hiểu câu hỏi của bạn."
