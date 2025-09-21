// utils/api.js
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export async function sendFrontendOnboarding(answers) {
  try {
    const res = await fetch(`${API_URL}/api/onboarding/frontend`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    });
    return await res.json();
  } catch (err) {
    console.error("Error sending frontend onboarding:", err);
    return { status: "error" };
  }
}

export async function sendChatMessage(message, mood) {
  try {
    const res = await fetch(`${API_URL}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, mood }),
    });
    return await res.json();
  } catch (err) {
    console.error("Error sending chat message:", err);
    return { reply: "Sorry, I couldn’t reach the server." };
  }
}
