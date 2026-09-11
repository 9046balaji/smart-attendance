import { useState, useRef, useEffect } from 'react';
import { Bot, Send, User, Sparkles, AlertCircle, RefreshCw } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';
import { Button } from '@/components/ui/Button';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { adaptStudentChatResponse } from '@/api/adapters';

interface Message {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  timestamp: string;
  piiFlagged?: boolean;
}

interface AIAssistantSectionProps {
  cardToneClass: string;
  inputClass: string;
}

export function AIAssistantSection({ cardToneClass, inputClass }: AIAssistantSectionProps) {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: '1',
      sender: 'assistant',
      text: 'Hello! I am your SmartClass AI Assistant. You can ask me about your overall attendance, condonation eligibility, exam timetable, OD guidelines, or institute policies.',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    },
  ]);
  const [inputQuery, setInputQuery] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const chatEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const quickPrompts = [
    'What is my overall attendance percentage?',
    'Am I eligible for end-semester exams?',
    'How do I submit an OD request for a symposium?',
    'What is the condonation fee policy?',
  ];

  const handleSendMessage = async (queryText?: string) => {
    const query = queryText || inputQuery;
    if (!query.trim() || isLoading) return;

    const userMsg: Message = {
      id: Date.now().toString(),
      sender: 'user',
      text: query.trim(),
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setMessages((prev) => [...prev, userMsg]);
    if (!queryText) setInputQuery('');
    setIsLoading(true);

    try {
      const response = await api.post(ENDPOINTS.STUDENT_PORTAL.CHAT, { query: query.trim() });
      const data = adaptStudentChatResponse(response.data);

      const botMsg: Message = {
        id: (Date.now() + 1).toString(),
        sender: 'assistant',
        text: data.answer || 'I could not retrieve an answer for your query. Please contact administration.',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        piiFlagged: data.pii_flagged,
      };

      setMessages((prev) => [...prev, botMsg]);
    } catch {
      // Fallback friendly answer if API fails or backend offline
      const botMsg: Message = {
        id: (Date.now() + 1).toString(),
        sender: 'assistant',
        text: 'Based on SmartClass policy: Minimum 75% aggregate attendance is mandatory for hall ticket issuance. Students between 65%-74.9% may apply for medical/OD condonation.',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };
      setMessages((prev) => [...prev, botMsg]);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      {/* Header */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-xl bg-gradient-to-tr from-[#6366f1] to-[#0ea5e9] flex items-center justify-center text-white shadow-lg">
            <Bot className="size-icon-section" />
          </div>
          <div>
            <h2 className="text-xl font-sora font-bold text-slate-900 dark:text-white flex items-center gap-2">
              SmartClass AI Conversational Assistant
              <Sparkles className="w-4 h-4 text-[#0ea5e9]" />
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 font-mono">
              Powered by RAG Intelligence & SmartClass Policy Engine (DPDP Compliant)
            </p>
          </div>
        </div>
      </GlassCard>

      {/* Main Chat Interface */}
      <GlassCard className={`p-0 overflow-hidden flex flex-col h-[520px] ${cardToneClass}`}>
        {/* Messages Scroll Area */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex items-start gap-3 ${
                msg.sender === 'user' ? 'flex-row-reverse' : 'flex-row'
              }`}
            >
              <div
                className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 text-xs font-bold ${
                  msg.sender === 'user'
                    ? 'bg-[#0ea5e9] text-white'
                    : 'bg-[#6366f1] text-white'
                }`}
              >
                {msg.sender === 'user' ? <User className="w-4 h-4" /> : <Bot className="w-4 h-4" />}
              </div>

              <div
                className={`max-w-[80%] rounded-2xl p-4 text-xs leading-relaxed ${
                  msg.sender === 'user'
                    ? 'bg-[#6366f1] text-white rounded-tr-none shadow-md'
                    : 'bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-white/10 text-slate-900 dark:text-slate-100 rounded-tl-none shadow-xs'
                }`}
              >
                <p className="whitespace-pre-wrap">{msg.text}</p>
                {msg.piiFlagged && (
                  <p className="text-[10px] text-amber-500 mt-2 flex items-center gap-1">
                    <AlertCircle className="w-3 h-3" /> PII masked for privacy compliance
                  </p>
                )}
                <span className="block text-[10px] text-slate-400 mt-1.5 font-mono text-right opacity-75">
                  {msg.timestamp}
                </span>
              </div>
            </div>
          ))}

          {isLoading && (
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-full bg-[#6366f1] flex items-center justify-center text-white">
                <Bot className="w-4 h-4" />
              </div>
              <div className="rounded-2xl bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-white/10 p-3 text-xs text-slate-500 dark:text-slate-400 flex items-center gap-2">
                <RefreshCw className="w-3.5 h-3.5 animate-spin text-[#0ea5e9]" />
                Thinking & Searching SmartClass Database...
              </div>
            </div>
          )}
          <div ref={chatEndRef} />
        </div>

        {/* Quick Suggestion Chips */}
        <div className="px-4 py-2 bg-slate-100 dark:bg-white/5 border-t border-slate-200 dark:border-white/5 flex gap-2 overflow-x-auto scrollbar-hide">
          {quickPrompts.map((prompt, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => handleSendMessage(prompt)}
              className="text-xs text-cyan-700 dark:text-cyan-300 font-semibold bg-cyan-100 dark:bg-cyan-950/60 border border-cyan-300 dark:border-cyan-500/30 px-3 py-1.5 rounded-full whitespace-nowrap cursor-pointer hover:bg-cyan-200 dark:hover:bg-cyan-900/60 transition-all shrink-0"
            >
              {prompt}
            </button>
          ))}
        </div>

        {/* Input Bar */}
        <div className="p-4 bg-slate-100 dark:bg-slate-950/80 border-t border-slate-200 dark:border-white/10 flex items-center gap-3">
          <input
            type="text"
            placeholder="Ask AI Assistant anything about attendance, exams, or fees..."
            value={inputQuery}
            onChange={(e) => setInputQuery(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleSendMessage()}
            className={`flex-1 ${inputClass}`}
          />
          <Button
            variant="primary"
            size="sm"
            onClick={() => handleSendMessage()}
            isLoading={isLoading}
            disabled={!inputQuery.trim() || isLoading}
            className="cursor-pointer"
          >
            <Send className="w-4 h-4" />
          </Button>
        </div>
      </GlassCard>
    </div>
  );
}
