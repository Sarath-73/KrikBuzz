import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import api, { createMatchWebSocketUrl } from './api'
import './App.css'

function readSession() {
  const token = localStorage.getItem('krikbuzz_token')
  const storedUser = localStorage.getItem('krikbuzz_user')

  return {
    token,
    user: storedUser ? JSON.parse(storedUser) : null,
  }
}

function AppLayout({ children, user, onLogout }) {
  return (
    <main className="app-shell">
      <header className="topbar">
        <Link className="brand" to="/">
          KRIKBUZZ LIVE
        </Link>
        <nav className="navigation" aria-label="Main navigation">
          <Link className="nav-link" to="/leaderboard">Leaderboard</Link>
          <Link className="nav-link" to="/chat">Fan chat</Link>
          {user ? (
            <>
              <span className="welcome">Hi, {user.name}</span>
              <Link className="nav-link" to="/match/demo">Live match</Link>
              <button className="nav-button" type="button" onClick={onLogout}>
                Logout
              </button>
            </>
          ) : (
            <>
              <Link className="nav-link" to="/login">
                Login
              </Link>
              <Link className="nav-button" to="/signup">
                Sign up
              </Link>
            </>
          )}
        </nav>
      </header>
      {children}
    </main>
  )
}

function HomePage({ user }) {
  const [matches, setMatches] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/api/matches')
      .then((response) => {
        setMatches(response.data)
      })
      .catch(() => {
        setError('Cannot load matches. Check that FastAPI is running.')
      })
      .finally(() => {
        setLoading(false)
      })
  }, [])

  return (
    <section className="match-page" aria-labelledby="page-title">
      <div className="section-heading">
        <div>
          <p className="eyebrow">MATCH CENTRE</p>
          <h1 id="page-title">Live matches</h1>
        </div>
        <div className="live-pill"><span aria-hidden="true"></span>LIVE</div>
      </div>

      {loading && <div className="status-card" role="status">Loading matches...</div>}
      {!loading && error && <div className="status-card error" role="alert">{error}</div>}
      {!loading && !error && matches.length === 0 && (
        <div className="status-card">No live matches are available.</div>
      )}

      <div className="match-grid">
        {matches.map((match) => (
          <article className="match-card" key={match.id}>
            <div className="match-card-meta">
              <span>{match.format}</span>
              <span className="status-live">LIVE</span>
            </div>
            <h2>{match.team_a} <small>vs</small> {match.team_b}</h2>
            <p className="venue">{match.venue}</p>
            <div className="match-score">
              <strong>{match.score.runs}/{match.score.wickets}</strong>
              <span>{match.score.overs} overs · RR {match.score.run_rate}</span>
            </div>
            <Link className="primary-link" to={`/match/${match.id}`}>
              Open match centre
            </Link>
          </article>
        ))}
      </div>
    </section>
  )
}

function LoginPage({ onLogin }) {
  const navigate = useNavigate()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setLoading(true)

    try {
      const response = await api.post('/api/auth/login', form)
      onLogin(response.data)
      navigate('/')
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          'Login failed. Check your email and password.',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthCard
      title="Welcome back"
      subtitle="Sign in to follow live cricket."
      onSubmit={handleSubmit}
      error={error}
      loading={loading}
      submitLabel="Login"
    >
      <label>
        Email
        <input
          type="email"
          value={form.email}
          onChange={(event) =>
            setForm((current) => ({ ...current, email: event.target.value }))
          }
          autoComplete="email"
          required
        />
      </label>
      <label>
        Password
        <input
          type="password"
          value={form.password}
          onChange={(event) =>
            setForm((current) => ({
              ...current,
              password: event.target.value,
            }))
          }
          autoComplete="current-password"
          required
        />
      </label>
    </AuthCard>
  )
}

function SignupPage({ onLogin }) {
  const navigate = useNavigate()
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setError('')
    setLoading(true)

    try {
      const response = await api.post('/api/auth/signup', form)
      onLogin(response.data)
      navigate('/')
    } catch (requestError) {
      setError(
        requestError.response?.data?.detail ||
          'Signup failed. Please check the form and try again.',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthCard
      title="Join Krikbuzz Live"
      subtitle="Create a fan account."
      onSubmit={submit}
      error={error}
      loading={loading}
      submitLabel="Create account"
    >
      <label>
        Name
        <input
          value={form.name}
          onChange={(event) =>
            setForm((current) => ({ ...current, name: event.target.value }))
          }
          autoComplete="name"
          minLength="2"
          required
        />
      </label>
      <label>
        Email
        <input
          type="email"
          value={form.email}
          onChange={(event) =>
            setForm((current) => ({ ...current, email: event.target.value }))
          }
          autoComplete="email"
          required
        />
      </label>
      <label>
        Password
        <input
          type="password"
          value={form.password}
          onChange={(event) =>
            setForm((current) => ({
              ...current,
              password: event.target.value,
            }))
          }
          autoComplete="new-password"
          minLength="8"
          required
        />
      </label>
    </AuthCard>
  )
}

function AuthCard({
  title,
  subtitle,
  onSubmit,
  error,
  loading,
  submitLabel,
  children,
}) {
  return (
    <section className="auth-card" aria-labelledby="auth-title">
      <p className="eyebrow">KRIKBUZZ ACCOUNT</p>
      <h1 id="auth-title">{title}</h1>
      <p className="subtitle">{subtitle}</p>
      <form onSubmit={onSubmit}>
        {children}
        {error && (
          <div className="status-card error" role="alert">
            {error}
          </div>
        )}
        <button className="primary-button" type="submit" disabled={loading}>
          {loading ? 'Please wait...' : submitLabel}
        </button>
      </form>
    </section>
  )
}

function MatchCentre({ user }) {
  const [match, setMatch] = useState(null)
  const [balls, setBalls] = useState([])
  const [chatMessages, setChatMessages] = useState([])
  const [leaderboard, setLeaderboard] = useState([])
  const [chatText, setChatText] = useState('')
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState('')
  const [error, setError] = useState('')
  const [predictionMessage, setPredictionMessage] = useState('')
  const [connected, setConnected] = useState(false)
  const sequenceRef = useRef(0)
  const seenSequencesRef = useRef(new Set())
  const matchId = 'demo'

  useEffect(() => {
    Promise.all([
      api.get('/api/matches'),
      api.get(`/api/matches/${matchId}/leaderboard`),
    ])
      .then(([matchesResponse, leaderboardResponse]) => {
        setMatch(
          matchesResponse.data.find((item) => item.id === matchId) || null,
        )
        setLeaderboard(leaderboardResponse.data)
      })
      .catch(() => setError('Could not load the live match.'))

    let socket
    let reconnectTimer
    function connect() {
      socket = new WebSocket(
        createMatchWebSocketUrl(matchId, sequenceRef.current),
      )
      socket.onopen = () => setConnected(true)
      socket.onmessage = (event) => {
        const payload = JSON.parse(event.data)
        if (
          payload.type === 'replay_start' ||
          payload.type === 'replay_end'
        ) {
          return
        }
        if (payload.type === 'chat') {
          setChatMessages((current) => [...current.slice(-49), payload.data])
          return
        }
        if (payload.type === 'ai_commentary') {
          setBalls((current) =>
            current.map((ball) =>
              ball.sequence === payload.sequence
                ? { ...ball, ai_commentary: payload.ai_commentary }
                : ball,
            ),
          )
          return
        }
        if (
          typeof payload.sequence === 'number' &&
          seenSequencesRef.current.has(payload.sequence)
        ) {
          return
        }
        if (typeof payload.sequence === 'number') {
          seenSequencesRef.current.add(payload.sequence)
          sequenceRef.current = Math.max(
            sequenceRef.current,
            payload.sequence,
          )
        }
        setBalls((current) => {
          const merged = new Map(
            [...current, payload].map((ball) => [ball.sequence, ball]),
          )
          return [...merged.values()]
            .sort((a, b) => b.sequence - a.sequence)
            .slice(0, 30)
        })
        if (payload.score) {
          setMatch((current) =>
            current
              ? { ...current, score: payload.score }
              : current,
          )
        }
      }
      socket.onclose = () => {
        setConnected(false)
        reconnectTimer = window.setTimeout(connect, 1500)
      }
      socket.onerror = () => socket.close()
    }
    connect()

    return () => {
      window.clearTimeout(reconnectTimer)
      socket?.close()
    }
  }, [])

  async function sendChat(event) {
    event.preventDefault()
    if (!chatText.trim()) return
    try {
      await api.post(`/api/matches/${matchId}/chat`, { message: chatText })
      setChatText('')
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not send message.')
    }
  }

  async function submitPrediction(bucket) {
    setPredictionMessage('')
    try {
      const response = await api.post(`/api/matches/${matchId}/predictions`, {
        bucket,
      })
      setPredictionMessage(`Prediction saved for over ${response.data.over_number}.`)
    } catch (requestError) {
      setPredictionMessage(
        requestError.response?.data?.detail || 'Prediction could not be saved.',
      )
    }
  }

  async function askQuestion(event) {
    event.preventDefault()
    if (!question.trim()) return
    setAnswer('')
    try {
      const response = await api.post(`/api/matches/${matchId}/ask`, {
        question,
      })
      setAnswer(response.data.answer)
    } catch {
      setAnswer('The match could not answer this question.')
    }
  }

  async function refreshLeaderboard() {
    const response = await api.get(`/api/matches/${matchId}/leaderboard`)
    setLeaderboard(response.data)
  }

  return (
    <section className="live-page">
      {error && <div className="status-card error" role="alert">{error}</div>}
      {match && (
        <div className="scoreboard">
          <div className="scoreboard-heading">
            <div>
              <p className="eyebrow">{match.venue}</p>
              <h1>{match.team_a} vs {match.team_b}</h1>
              <p className="match-user">
                Logged in as <strong>{user ? user.name : 'Guest fan'}</strong>
              </p>
            </div>
            <span className={connected ? 'socket-live' : 'socket-offline'}>
              {connected ? 'Live connection' : 'Reconnecting'}
            </span>
          </div>
          <div className="scoreboard-grid">
            <div className="team-score">
              <span>{match.team_a}</span>
              <strong>{match.score.runs}/{match.score.wickets}</strong>
            </div>
            <div className="score-meta">
              <span><b>{match.score.overs}</b> Overs</span>
              <span><b>{match.score.run_rate}</b> Run rate</span>
            </div>
          </div>
        </div>
      )}

      <div className="live-layout">
        <section className="panel balls-panel">
          <div className="panel-heading"><h2>Ball by ball</h2></div>
          {balls.length === 0 ? (
            <div className="empty-state">Waiting for the first delivery...</div>
          ) : (
            <div className="ball-list">
              {[...balls].reverse().map((ball) => (
                <article className="ball-item" key={ball.sequence}>
                  <div className={`ball-result ${ball.is_wicket ? 'wicket' : ''}`}>
                    {ball.is_wicket ? 'W' : ball.is_wide ? 'WD' : ball.is_no_ball ? 'NB' : ball.runs}
                  </div>
                  <div>
                    <strong>{ball.over_number}.{ball.ball_number}</strong>
                    <p>{ball.commentary}</p>
                    {ball.ai_commentary && <em>AI: {ball.ai_commentary}</em>}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <aside className="side-stack">
          <section className="panel">
            <div className="panel-heading"><h2>Predict next over</h2></div>
            <div className="prediction-buttons">
              {['0-5', '6-10', '11+'].map((bucket) => (
                <button type="button" key={bucket} onClick={() => submitPrediction(bucket)}>
                  {bucket}
                </button>
              ))}
            </div>
            {predictionMessage && <p className="small-message">{predictionMessage}</p>}
          </section>

          <section className="panel">
            <div className="panel-heading">
              <h2>Leaderboard</h2>
              <button className="text-button" type="button" onClick={refreshLeaderboard}>Refresh</button>
            </div>
            {leaderboard.length === 0 ? (
              <div className="empty-state">Scores will appear after the first over.</div>
            ) : (
              leaderboard.slice(0, 5).map((entry) => (
                <div className="leader-row" key={entry.user_id}>
                  <span>{entry.rank}. {entry.name}</span>
                  <strong>{entry.points}</strong>
                </div>
              ))
            )}
          </section>

          <section className="panel">
            <div className="panel-heading"><h2>Ask the Match</h2></div>
            <form className="ask-form" onSubmit={askQuestion}>
              <input
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder="How many wickets have fallen?"
              />
              <button type="submit">Ask</button>
            </form>
            {answer && <div className="ai-answer">{answer}</div>}
          </section>
        </aside>

        <section className="panel chat-panel">
          <div className="panel-heading"><h2>Fan chat</h2></div>
          <div className="chat-messages">
            {chatMessages.length === 0 ? (
              <div className="empty-state">Start the conversation.</div>
            ) : chatMessages.map((message) => (
              <div className="chat-message" key={message.id}>
                <strong>{message.name}</strong>
                <span>{message.message}</span>
              </div>
            ))}
          </div>
          {user ? (
            <form className="chat-form" onSubmit={sendChat}>
              <input
                value={chatText}
                onChange={(event) => setChatText(event.target.value)}
                maxLength="500"
                placeholder="Message the fans..."
              />
              <button type="submit">Send</button>
            </form>
          ) : (
            <Link className="primary-link" to="/login">Sign in to chat</Link>
          )}
        </section>
      </div>
    </section>
  )
}

function LeaderboardPage() {
  const [leaderboard, setLeaderboard] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/api/matches/demo/leaderboard')
      .then((response) => setLeaderboard(response.data))
      .catch(() => setError('Could not load the leaderboard.'))
      .finally(() => setLoading(false))
  }, [])

  return (
    <section className="match-page" aria-labelledby="leaderboard-title">
      <div className="section-heading">
        <div>
          <p className="eyebrow">DEMO MATCH</p>
          <h1 id="leaderboard-title">Prediction leaderboard</h1>
        </div>
        <Link className="primary-link" to="/match/demo">Live match</Link>
      </div>

      {loading && <div className="status-card" role="status">Loading scores...</div>}
      {!loading && error && <div className="status-card error" role="alert">{error}</div>}
      {!loading && !error && leaderboard.length === 0 && (
        <div className="status-card">No prediction scores yet.</div>
      )}

      {leaderboard.length > 0 && (
        <div className="leaderboard-card">
          {leaderboard.map((entry) => (
            <div className="leaderboard-row" key={entry.user_id}>
              <div className="leaderboard-rank">#{entry.rank}</div>
              <strong>{entry.name}</strong>
              <span>{entry.points} points</span>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

function FanChatPage({ user }) {
  const [messages, setMessages] = useState([])
  const [chatText, setChatText] = useState('')
  const [error, setError] = useState('')
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    let socket
    let reconnectTimer

    function connect() {
      socket = new WebSocket(createMatchWebSocketUrl('demo', 0))
      socket.onopen = () => setConnected(true)
      socket.onmessage = (event) => {
        const payload = JSON.parse(event.data)
        if (payload.type === 'chat') {
          setMessages((current) => [...current.slice(-49), payload.data])
        }
      }
      socket.onclose = () => {
        setConnected(false)
        reconnectTimer = window.setTimeout(connect, 1500)
      }
      socket.onerror = () => socket.close()
    }

    connect()
    return () => {
      window.clearTimeout(reconnectTimer)
      socket?.close()
    }
  }, [])

  async function sendChat(event) {
    event.preventDefault()
    if (!chatText.trim()) return

    try {
      await api.post('/api/matches/demo/chat', { message: chatText })
      setChatText('')
      setError('')
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not send message.')
    }
  }

  return (
    <section className="match-page" aria-labelledby="chat-title">
      <div className="section-heading">
        <div>
          <p className="eyebrow">DEMO MATCH</p>
          <h1 id="chat-title">Fan chat</h1>
        </div>
        <span className={connected ? 'socket-live' : 'socket-offline'}>
          {connected ? 'Live connection' : 'Reconnecting'}
        </span>
      </div>

      {error && <div className="status-card error" role="alert">{error}</div>}
      <div className="fan-chat-card">
        <div className="chat-messages">
          {messages.length === 0 ? (
            <div className="empty-state">No live fan messages yet.</div>
          ) : messages.map((message) => (
            <div className="chat-message" key={message.id}>
              <strong>{message.name}</strong>
              <span>{message.message}</span>
            </div>
          ))}
        </div>

        {user ? (
          <form className="chat-form" onSubmit={sendChat}>
            <input
              value={chatText}
              onChange={(event) => setChatText(event.target.value)}
              maxLength="500"
              placeholder="Message the fans..."
            />
            <button type="submit">Send</button>
          </form>
        ) : (
          <Link className="primary-link" to="/login">Sign in to chat</Link>
        )}
      </div>
    </section>
  )
}

function App() {
  const initialSession = readSession()
  const [user, setUser] = useState(initialSession.user)
  const navigate = useNavigate()

  useEffect(() => {
    if (!initialSession.token) {
      setUser(null)
      return
    }

    api
      .get('/api/auth/me')
      .then((response) => {
        localStorage.setItem(
          'krikbuzz_user',
          JSON.stringify(response.data),
        )
        setUser(response.data)
      })
      .catch(() => {
        localStorage.removeItem('krikbuzz_token')
        localStorage.removeItem('krikbuzz_user')
        setUser(null)
      })
  }, [])

  function handleLogin(authResult) {
    localStorage.setItem('krikbuzz_token', authResult.access_token)
    localStorage.setItem('krikbuzz_user', JSON.stringify(authResult.user))
    setUser(authResult.user)
  }

  function handleLogout() {
    localStorage.removeItem('krikbuzz_token')
    localStorage.removeItem('krikbuzz_user')
    setUser(null)
    navigate('/login')
  }

  return (
    <AppLayout user={user} onLogout={handleLogout}>
      <Routes>
        <Route path="/" element={<HomePage user={user} />} />
        <Route path="/match/:matchId" element={<MatchCentre user={user} />} />
        <Route path="/leaderboard" element={<LeaderboardPage />} />
        <Route path="/chat" element={<FanChatPage user={user} />} />
        <Route
          path="/login"
          element={
            user ? <Navigate to="/" replace /> : <LoginPage onLogin={handleLogin} />
          }
        />
        <Route
          path="/signup"
          element={
            user ? <Navigate to="/" replace /> : <SignupPage onLogin={handleLogin} />
          }
        />
      </Routes>
    </AppLayout>
  )
}

export default App
