"use client";
import React, { useState, useEffect, useRef } from "react";
import WelcomeScreen from "../../components/WelcomeScreen";
import OnboardingQuestions from "../../components/OnboardingQuestions";
import ChatInterface from "../../components/ChatInterface";
import CrisisMode from "../../components/CrisisMode";
import FloatingParticles from "../../components/FloatingParticles";
import { themes, onboardingQuestions, badges } from "../../components/constants";
import { sendFrontendOnboarding, sendChatMessage } from "@/utils/api"; // ✅ backend API

// Main app component
export default function Home() {
  const [step, setStep] = useState("welcome"); // welcome, onboarding, chat, crisis
  const [currentQuestion, setCurrentQuestion] = useState(0);
  const [answers, setAnswers] = useState({});
  const [mood, setMood] = useState("happy");
  const [messages, setMessages] = useState([]);
  const [inputMessage, setInputMessage] = useState("");
  const [isListening, setIsListening] = useState(false);
  const [isResponding, setIsResponding] = useState(false);
  const [isCrisis, setIsCrisis] = useState(false);
  const [earnedBadges, setEarnedBadges] = useState([]);
  const [showBadgeModal, setShowBadgeModal] = useState(false);
  const [newBadge, setNewBadge] = useState(null);

  const messagesEndRef = useRef(null); // ✅ bottom scroll reference
  const chatSectionRef = useRef(null);
  const theme = themes[isCrisis ? "crisis" : mood];

  // ✅ Auto scroll whenever messages change
  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages]);

  // ✅ Handle onboarding answer
  const handleAnswer = async (answer) => {
    const updatedAnswers = {
      ...answers,
      [onboardingQuestions[currentQuestion].id]: answer,
    };
    setAnswers(updatedAnswers);

    if (onboardingQuestions[currentQuestion].type === "mood") {
      setMood(answer);
    }

    if (currentQuestion < onboardingQuestions.length - 1) {
      setCurrentQuestion(currentQuestion + 1);
    } else {
      // ✅ Onboarding complete → send to backend
      await sendFrontendOnboarding(updatedAnswers);

      // Switch to chat
      setStep("chat");
      setMessages([
        {
          type: "ai",
          content: `Thanks for sharing those details with me 💙. Let's get started.`,
          timestamp: new Date(),
        },
      ]);
    }
  };

  // Handle Get Started button click with smooth scroll
  const handleGetStarted = () => {
    setStep("onboarding");
    setTimeout(() => {
      if (chatSectionRef.current) {
        chatSectionRef.current.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });
      }
    }, 100);
  };

  // ✅ Handle sending message → backend
  const handleSendMessage = async () => {
    if (!inputMessage.trim()) return;

    const newMessage = {
      type: "user",
      content: inputMessage,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, newMessage]);
    setInputMessage("");
    setIsListening(true);

    // Crisis detection
    const crisisKeywords = [
      "hurt myself",
      "end it all",
      "suicide",
      "kill myself",
      "want to die",
    ];
    const isCrisisMessage = crisisKeywords.some((keyword) =>
      inputMessage.toLowerCase().includes(keyword)
    );

    if (isCrisisMessage) {
      setIsCrisis(true);
      setStep("crisis");
      return;
    }

    try {
      setIsResponding(true);

      // ✅ Add temporary typing indicator
      const typingIndicator = {
        type: "ai",
        content: "💬 AI is typing...",
        timestamp: new Date(),
        temporary: true,
      };
      setMessages((prev) => [...prev, typingIndicator]);

      const res = await sendChatMessage(newMessage.content, mood);

      // Remove typing indicator before adding real reply
      setMessages((prev) =>
        prev.filter((msg) => !msg.temporary).concat({
          type: "ai",
          content: res.reply || "Sorry, I couldn’t get a reply.",
          timestamp: new Date(),
        })
      );

      setIsResponding(false);

      // Random badge earning
      if (Math.random() > 0.7 && earnedBadges.length < badges.length) {
        const availableBadges = badges.filter(
          (badge) => !earnedBadges.includes(badge.id)
        );
        if (availableBadges.length > 0) {
          const randomBadge =
            availableBadges[Math.floor(Math.random() * availableBadges.length)];
          setNewBadge(randomBadge);
          setEarnedBadges((prev) => [...prev, randomBadge.id]);
          setShowBadgeModal(true);
        }
      }
    } catch (err) {
      // Remove typing indicator if error
      setMessages((prev) =>
        prev.filter((msg) => !msg.temporary).concat({
          type: "ai",
          content: "⚠️ Error connecting to the server.",
          timestamp: new Date(),
        })
      );
      setIsResponding(false);
    } finally {
      setIsListening(false);
    }
  };

  if (step === "crisis") {
    return <CrisisMode />;
  }

  return (
    <div
      className={`min-h-screen bg-gradient-to-br ${theme.background} transition-all duration-1000`}
    >
      <FloatingParticles theme={theme} />

      <div className="relative z-10 w-full h-full">
        {step === "welcome" && <WelcomeScreen onGetStarted={handleGetStarted} />}

        {step === "onboarding" && (
          <div ref={chatSectionRef}>
            <OnboardingQuestions
              currentQuestion={currentQuestion}
              mood={mood}
              theme={theme}
              onAnswer={handleAnswer}
              onBack={() => setStep("welcome")}
              inputMessage={inputMessage}
              setInputMessage={setInputMessage}
            />
          </div>
        )}

        {step === "chat" && (
          <>
            <ChatInterface
              mood={mood}
              theme={theme}
              messages={messages}
              inputMessage={inputMessage}
              setInputMessage={setInputMessage}
              isListening={isListening}
              isResponding={isResponding}
              isCrisis={isCrisis}
              earnedBadges={earnedBadges}
              onSendMessage={handleSendMessage}
              showBadgeModal={showBadgeModal}
              setShowBadgeModal={setShowBadgeModal}
              newBadge={newBadge}
            />
            {/* ✅ Invisible marker at the bottom of chat for auto-scroll */}
            <div ref={messagesEndRef} />
          </>
        )}
      </div>
    </div>
  );
}
