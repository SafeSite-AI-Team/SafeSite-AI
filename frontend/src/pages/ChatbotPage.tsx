import { useEffect, useRef, useState, type FormEvent } from 'react';
import { BookOpen, Bot, Send, Sparkles, User } from 'lucide-react';
import * as aiApi from '../api/ai';
import * as documentsApi from '../api/documents';
import { Badge, StatusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { Alert } from '../components/ui/EmptyState';
import { extractErrorMessage } from '../lib/errors';
import type {
  ChatMessageInput,
  GroqStatusResponse,
  KnowledgeBaseStatusResponse,
  SourceReference,
} from '../types/api';

interface DisplayMessage {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  isGreeting?: boolean;
  model?: string;
  grounded?: boolean;
  retrievalStatus?: string;
  retrievalWarning?: string | null;
  sources?: SourceReference[];
  latencyMs?: number;
}

const SUGGESTED_QUESTIONS = [
  'What PPE is required at a construction site?',
  'Why is a safety helmet important in crane zones?',
  'What should a supervisor do when a worker enters a restricted zone?',
  'What corrective action is recommended for missing reflective jackets?',
  'What safety procedures should be followed near heavy machinery?',
];

let msgCounter = 1;
const MAX_HISTORY_CONTENT_CHARS = 2000;
const MIN_QUESTION_CHARS = 2;

export function ChatbotPage() {
  const [aiStatus, setAiStatus] = useState<GroqStatusResponse | null>(null);
  const [kbStatus, setKbStatus] = useState<KnowledgeBaseStatusResponse | null>(null);
  const [messages, setMessages] = useState<DisplayMessage[]>([
    {
      id: msgCounter++,
      role: 'assistant',
      isGreeting: true,
      content:
        'Hello! I am the SafeSite AI safety assistant. Ask me construction-safety questions — I retrieve relevant passages from your authorized uploaded safety manuals before answering via Groq.',
    },
  ]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    aiApi
      .getAiStatus()
      .then(setAiStatus)
      .catch(() => {});
    documentsApi
      .getKnowledgeBaseStatus()
      .then(setKbStatus)
      .catch(() => {});
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const ask = async (questionText: string) => {
    const question = questionText.trim();
    if (!question || sending) return;
    if (question.length < MIN_QUESTION_CHARS) {
      setError('Please enter a question with at least 2 characters.');
      return;
    }

    setError(null);
    const history: ChatMessageInput[] = messages
      .filter((m) => !m.isGreeting)
      .map((m) => ({
        role: m.role,
        content: m.content.trim().slice(0, MAX_HISTORY_CONTENT_CHARS),
      }))
      .filter((m) => m.content.length > 0)
      .slice(-6);

    const userMsg: DisplayMessage = { id: msgCounter++, role: 'user', content: question };
    setMessages((prev) => [...prev, userMsg]);
    setInput('');
    setSending(true);

    try {
      const res = await aiApi.sendChatQuestion({ question, history });
      setMessages((prev) => [
        ...prev,
        {
          id: msgCounter++,
          role: 'assistant',
          content: res.answer,
          model: res.model,
          grounded: res.grounded_in_documents,
          retrievalStatus: res.retrieval_status,
          retrievalWarning: res.retrieval_warning,
          sources: res.sources,
          latencyMs: res.latency_ms,
        },
      ]);
    } catch (err) {
      // Remove the failed turn so it cannot pollute future history payloads.
      setMessages((prev) => prev.filter((m) => m.id !== userMsg.id));
      setInput(question);
      setError(extractErrorMessage(err, 'Unable to get a response from the AI safety chatbot.'));
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (evt: FormEvent) => {
    evt.preventDefault();
    void ask(input);
  };

  return (
    <div className="stack-md">
      <div className="chat-shell">
        <section className="card chat-window">
          <header className="card-header">
            <div>
              <h2 className="card-title">
                <Bot size={18} style={{ color: 'var(--orange-500)' }} /> Construction Safety
                Assistant
              </h2>
              <p className="card-subtitle">
                Connected to <code>POST /api/v1/ai/chat</code> · Grounded RAG with source citations
              </p>
            </div>
            {aiStatus && <StatusBadge status={aiStatus.status} />}
          </header>

          <div className="chat-messages">
            {messages.map((msg) => (
              <div key={msg.id} className={`chat-bubble-row ${msg.role === 'user' ? 'user' : ''}`}>
                <div className={`chat-avatar ${msg.role === 'user' ? 'user' : 'bot'}`}>
                  {msg.role === 'user' ? <User size={15} /> : <Bot size={16} />}
                </div>
                <div className={`chat-bubble ${msg.role === 'user' ? 'user' : 'bot'}`}>
                  <div>{msg.content}</div>

                  {msg.role === 'assistant' && msg.model && (
                    <div className="row-wrap" style={{ marginTop: 10, gap: 6 }}>
                      <Badge
                        tone={
                          msg.grounded
                            ? msg.retrievalStatus === 'keyword_fallback'
                              ? 'info'
                              : 'success'
                            : 'warning'
                        }
                      >
                        {msg.grounded
                          ? msg.retrievalStatus === 'keyword_fallback'
                            ? 'Grounded (lexical search)'
                            : msg.retrievalStatus === 'semantic_mongodb'
                              ? 'Grounded (semantic search)'
                              : 'Grounded in manuals'
                          : `Retrieval: ${msg.retrievalStatus}`}
                      </Badge>
                      <Badge tone="navy">{msg.model}</Badge>
                      {typeof msg.latencyMs === 'number' && (
                        <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                          {Math.round(msg.latencyMs)} ms
                        </span>
                      )}
                    </div>
                  )}

                  {msg.retrievalWarning && (
                    <div style={{ marginTop: 8 }}>
                      <Alert tone="warning">{msg.retrievalWarning}</Alert>
                    </div>
                  )}

                  {msg.sources && msg.sources.length > 0 && (
                    <div className="citation-list">
                      <div
                        style={{
                          fontSize: 11.5,
                          fontWeight: 700,
                          color: 'var(--text-heading)',
                          display: 'flex',
                          alignItems: 'center',
                          gap: 5,
                        }}
                      >
                        <BookOpen size={13} /> Source Citations ({msg.sources.length})
                      </div>
                      {msg.sources.map((src) => (
                        <div key={src.chunk_id} className="citation-item">
                          <div className="row-between" style={{ marginBottom: 3 }}>
                            <strong>
                              {src.document_title}{' '}
                              {src.page_number !== null
                                ? `· p. ${src.page_number}`
                                : `· chunk ${src.chunk_index}`}
                            </strong>
                            <span className="mono" style={{ fontSize: 10.5 }}>
                              {src.score.toFixed(3)}
                            </span>
                          </div>
                          <div style={{ color: 'var(--text-secondary)' }}>{src.snippet}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {sending && (
              <div className="chat-bubble-row">
                <div className="chat-avatar bot">
                  <Sparkles size={15} className="spinner" />
                </div>
                <div className="chat-bubble bot" style={{ color: 'var(--text-muted)' }}>
                  Retrieving safety manuals and generating grounded answer…
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>

          {error && (
            <div style={{ padding: '0 20px 10px' }}>
              <Alert tone="error">{error}</Alert>
            </div>
          )}

          <form onSubmit={handleSubmit} className="chat-composer">
            <textarea
              className="form-textarea"
              style={{ minHeight: 46, maxHeight: 130, flex: 1 }}
              placeholder="Ask about PPE, restricted zones, crane safety, or uploaded manuals…"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  void ask(input);
                }
              }}
              disabled={sending}
            />
            <Button type="submit" loading={sending} disabled={!input.trim()}>
              <Send size={15} /> Send
            </Button>
          </form>
        </section>

        <div className="stack-md">
          <Card title="Assistant Status" subtitle="Live configuration checks">
            <div className="stack-md" style={{ gap: 10 }}>
              <div className="kv-item">
                <div className="kv-label">Groq Model</div>
                <div className="kv-value mono" style={{ fontSize: 12 }}>
                  {aiStatus?.model ?? 'Unconfigured'}
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Indexed Safety Docs</div>
                <div className="kv-value">
                  {kbStatus
                    ? `${kbStatus.documents_indexed} docs (${kbStatus.faiss.vector_count} vectors)`
                    : '—'}
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Embeddings Runtime</div>
                <div className="kv-value" style={{ fontSize: 12.5 }}>
                  {kbStatus?.embeddings.ready
                    ? kbStatus.embeddings.embedding_backend === 'fastembed_onnx'
                      ? 'Ready (FastEmbed ONNX)'
                      : 'Ready (all-MiniLM-L6-v2)'
                    : 'Not installed (lexical DB search active)'}
                </div>
              </div>
            </div>
          </Card>

          <Card title="Suggested Prompts" subtitle="Click to send">
            <div className="stack-md" style={{ gap: 8 }}>
              {SUGGESTED_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  className="chat-prompt-btn"
                  disabled={sending}
                  onClick={() => void ask(q)}
                >
                  {q}
                </button>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
