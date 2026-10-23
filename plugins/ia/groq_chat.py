from groq import Groq

class GroqChatSession:
    def __init__(self, api_key: str, model: str = "openai/gpt-oss-120b"):
        self.client = Groq(api_key=api_key)
        self.model = model
        self.messages = [
            {
                "role": "system",
                "content": "You are a helpful assistant. Format all responses using Telegram-compatible HTML tags: <b>bold</b>, <i>italic</i>, <code>code</code>, <pre>code block</pre>, <a href='url'>link text</a>. Use <br> for line breaks. Format lists with <ul><li>item</li></ul> or just use <br>• item. Keep responses well-structured and easy to read in Telegram."
            }
        ]

    def add_user_message(self, content: str):
        self.messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content: str):
        self.messages.append({"role": "assistant", "content": content})

    def chat(self, user_input: str = "") -> str:
        self.add_user_message(user_input)
        
        chat_completion = self.client.chat.completions.create(
            model=self.model,
            messages=self.messages
        )
        reply = chat_completion.choices[0].message.content
        self.add_assistant_message(reply)
        return reply

    def reset(self):
        self.messages = []
