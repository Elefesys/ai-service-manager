import { FormEvent, Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, ApiError, Business, Session } from './api';
import { BillingPanel } from './BillingPanel';
import { ConfigurationPanel } from './ConfigurationPanel';
import { IntakePanel } from './IntakePanel';
import { DurationCasesPanel } from './DurationCasesPanel';
import { ReferencePortfolio } from './PortfolioPanel';
import { MessagingPanel } from './MessagingPanel';
import { OwnerCalendar } from './OwnerCalendar';
import { OwnerSettingsOverview } from './OwnerSettingsOverview';
import { EscalationsPanel } from './EscalationsPanel';
import { PaymentReconciliationReview } from './PaymentReconciliationReview';
import { FiscalReceiptTasks } from './FiscalReceiptTasks';
import { ReminderTasks } from './ReminderTasks';
import type { ReminderTarget } from './ReminderTasks';
import { PaymentReturn } from './PaymentReturn';
import type { ApprovalSelection, EscalationContext } from './escalation-api';

type Phase = 'checking' | 'anonymous' | 'authenticated' | 'recovering' | 'uncertain';
const message = (error: unknown) => error instanceof ApiError && error.code === 'RATE_LIMITED' ? `Слишком много запросов. Повторите позже${error.retryAfter ? ` (${error.retryAfter})` : ''}.` : 'Сервис временно недоступен. Повторите проверку.';

export function App({ pathname = window.location.pathname }: { pathname?: string }) {
  if (pathname === '/payment-return') return <PaymentReturn />;
  if (pathname.startsWith('/ops')) return <Ops />;
  return <Console />;
}

function Console() {
  const [phase, setPhase] = useState<Phase>('checking');
  const [session, setSession] = useState<Session | null>(null);
  const [workspace, setWorkspace] = useState('');
  const [deniedOwner, setDeniedOwner] = useState<{ session: Session; workspace: string } | null>(null);
  const ownerBlocked = !!session && deniedOwner?.session === session && deniedOwner.workspace === workspace;
  const ownerSession = phase === 'authenticated' && !ownerBlocked ? session : null;
  const [businesses, setBusinesses] = useState<Business[] | null>(null);
  const [selected, setSelected] = useState<Business | null>(null);
  const [businessPending, setBusinessPending] = useState(false);
  const [workspaceDialogSelected, setWorkspaceDialogSelected] = useState(false);
  const selectedId = selected?.id;
  const businessScope = useMemo(() => selectedId ? {workspace, business: selectedId} : null, [workspace, selectedId]);
  const [reminderTarget, setReminderTarget] = useState<ReminderTarget | null>(null);
  const attentionHeading = useRef<HTMLHeadingElement>(null);
  const [recheckingBusiness, setRecheckingBusiness] = useState(false);
  const [ownerDecision, setOwnerDecision] = useState<EscalationContext | null>(null);
  const [commercialApproval,setCommercialApproval] = useState<ApprovalSelection|null>(null);
  const [commercialDecision,setCommercialDecision] = useState<ApprovalSelection|null>(null);
  const clearNavigation = useCallback(() => {
    setReminderTarget(null);
    setOwnerDecision(null);
    setCommercialApproval(null);
    setCommercialDecision(null);
  }, []);
  const denyOwner = useCallback(() => {
    if (session) setDeniedOwner({session, workspace});
    setWorkspaceDialogSelected(false);
    clearNavigation();
  }, [session, workspace, clearNavigation]);
  const navigationSession = businessPending ? null : ownerSession;
  const inboxSession = workspaceDialogSelected ? ownerSession : navigationSession;
  const attention = businessScope && navigationSession?.memberships.some(m => m.workspace_id === workspace && m.role === 'OWNER');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const businessGeneration = useRef(0);
  const authSequence = useRef(0);
  const authControllers = useRef(new Set<AbortController>());
  const businessControllers = useRef(new Set<AbortController>());
  const mounted = useRef(true);
  const logoutIntent = useRef(false);
  const lastContext = useRef({ actor: '', workspace: '' });
  const beginAuth = useCallback(() => {
    setRecheckingBusiness(false);
    const owner = ++authSequence.current;
    authControllers.current.forEach((controller) => controller.abort());
    authControllers.current.clear();
    const controller = new AbortController();
    authControllers.current.add(controller);
    return { owner, controller };
  }, []);
  const ownsAuth = useCallback((owner: number, controller: AbortController) => mounted.current && owner === authSequence.current && !controller.signal.aborted, []);
  const clearProtected = useCallback(() => {
    businessGeneration.current++;
    businessControllers.current.forEach((controller) => controller.abort());
    businessControllers.current.clear();
    setSession(null); setWorkspace(''); setBusinesses(null); setSelected(null);
    setDeniedOwner(null);
    setBusinessPending(false);
    setWorkspaceDialogSelected(false);
    setRecheckingBusiness(false);
    clearNavigation();
  }, [clearNavigation]);
  const invalidateAuth = useCallback((notice: string) => {
    authSequence.current++;
    authControllers.current.forEach((controller) => controller.abort());
    authControllers.current.clear();
    logoutIntent.current = false;
    clearProtected();
    setBusy(false);
    setPhase('anonymous');
    setError(notice);
  }, [clearProtected]);
  const expireCalendarSession = useCallback(() => invalidateAuth('Сессия завершена. Войдите снова.'), [invalidateAuth]);
  const businessEpoch = businessGeneration.current;
  const expireAttention = useCallback(() => {
    if (businessGeneration.current === businessEpoch) expireCalendarSession();
  }, [businessEpoch, expireCalendarSession]);
  const denyAttention = useCallback(() => {
    if (businessGeneration.current === businessEpoch) denyOwner();
  }, [businessEpoch, denyOwner]);
  const accept = useCallback((next: Session, owner: number, controller: AbortController) => {
    if (!ownsAuth(owner, controller)) return false;
    const preferred = lastContext.current.actor === next.user_account_id && next.memberships.some(m => m.workspace_id === lastContext.current.workspace) ? lastContext.current.workspace : next.memberships[0]?.workspace_id ?? '';
    lastContext.current = { actor: next.user_account_id, workspace: preferred };
    clearProtected(); setSession(next); setWorkspace(preferred); setPhase('authenticated'); setError('');
    return true;
  }, [clearProtected, ownsAuth]);

  const checkSession = useCallback(async (recovery = false, expected?: Session) => {
    const { owner, controller } = beginAuth();
    if (expected) setRecheckingBusiness(true);
    else setPhase(recovery ? 'recovering' : 'checking');
    setError('');
    try {
      const actual = await api.session(controller.signal);
      if (!ownsAuth(owner, controller)) return;
      if (logoutIntent.current) {
        clearProtected(); setPhase('recovering');
        await finishLogout(actual, false);
      } else if (!expected || JSON.stringify(actual) !== JSON.stringify(expected)) {
        accept(actual, owner, controller);
      }
    }
    catch (e) {
      if (!ownsAuth(owner, controller)) return;
      clearProtected();
      if (e instanceof ApiError && e.status === 401 && e.code === 'SESSION_REQUIRED') { logoutIntent.current = false; setPhase('anonymous'); }
      else { setPhase('uncertain'); setError(message(e)); }
    } finally {
      if (expected && ownsAuth(owner, controller)) setRecheckingBusiness(false);
      authControllers.current.delete(controller);
    }
  }, [accept, beginAuth, clearProtected, ownsAuth]);

  useEffect(() => { mounted.current = true; void checkSession(); return () => { mounted.current = false; authSequence.current++; authControllers.current.forEach((controller) => controller.abort()); businessControllers.current.forEach((controller) => controller.abort()); }; }, [checkSession]);
  useEffect(() => {
    const verify = () => {
      if (document.visibilityState === 'visible' && session && !busy) {
        // Hold the business view during focus validation so a same-session
        // response does not reset a form the owner has open in another tab.
        void checkSession(true, selected && ownerSession ? session : undefined);
      }
    };
    window.addEventListener('focus', verify); document.addEventListener('visibilitychange', verify);
    return () => { window.removeEventListener('focus', verify); document.removeEventListener('visibilitychange', verify); };
  }, [session, busy, selected, ownerSession, checkSession]);
  useEffect(() => {
    if (!session || !workspace) { setBusinesses(session ? [] : null); return; }
    const owner = ++businessGeneration.current; const c = new AbortController(); businessControllers.current.add(c); setBusinesses(null); setSelected(null);
    void api.businesses(workspace, c.signal).then(items => { if (!c.signal.aborted && owner === businessGeneration.current) setBusinesses(items); }).catch((e) => {
      if (c.signal.aborted || owner !== businessGeneration.current) return;
      setBusinesses([]); setSelected(null);
      if (e instanceof ApiError && e.status === 401 && e.code === 'SESSION_REQUIRED') invalidateAuth('Сессия завершена. Войдите снова.');
      else if (e instanceof ApiError && e.status === 403) setError('Нет доступа к выбранному Workspace.');
      else if (e instanceof ApiError && e.status === 404) setError('Workspace не найден или недоступен.');
      else setError(message(e));
    }).finally(() => businessControllers.current.delete(c));
    return () => c.abort();
  }, [workspace, session, invalidateAuth]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (busy) return; setBusy(true); setError('');
    const form = event.currentTarget; const data = new FormData(form); const loginValue = String(data.get('login') ?? ''); const password = String(data.get('password') ?? '');
    const passwordInput = form.elements.namedItem('password') as HTMLInputElement; passwordInput.value = '';
    if (loginValue.length < 3 || loginValue.length > 72 || password.length < 15 || password.length > 128) { setError('Проверьте длину логина и пароля.'); setBusy(false); return; }
    const { owner, controller } = beginAuth();
    try {
      const challenge = await api.bootstrap(controller.signal);
      if (!ownsAuth(owner, controller)) return;
      const actual = await api.login(loginValue, password, challenge.csrf_token, controller.signal);
      if (accept(actual, owner, controller)) logoutIntent.current = false;
    }
    catch (e) {
      if (!ownsAuth(owner, controller)) return;
      if (e instanceof ApiError && e.code === 'INVALID_CREDENTIALS') { clearProtected(); setPhase('anonymous'); setError('Неверный логин или пароль.'); }
      else await recoverMutation(e);
    } finally { if (ownsAuth(owner, controller)) setBusy(false); authControllers.current.delete(controller); }
  }
  async function recoverMutation(cause: unknown, intent = false) {
    const { owner, controller } = beginAuth();
    if (intent) logoutIntent.current = true;
    clearProtected(); setPhase('recovering'); setError('Результат операции уточняется у сервера…');
    try {
      const actual = await api.session(controller.signal);
      if (!ownsAuth(owner, controller)) return;
      if (logoutIntent.current) await finishLogout(actual, false);
      else accept(actual, owner, controller);
    } catch (e) {
      if (!ownsAuth(owner, controller)) return;
      if (e instanceof ApiError && e.status === 401 && e.code === 'SESSION_REQUIRED') { logoutIntent.current = false; clearProtected(); setPhase('anonymous'); setError(intent ? 'Выход подтверждён текущей проверкой сессии.' : 'Сессия не создана. Попробуйте войти снова.'); }
      else { setPhase('uncertain'); setError(message(cause)); }
    } finally { if (ownsAuth(owner, controller)) setBusy(false); authControllers.current.delete(controller); }
  }
  async function finishLogout(actual = session, allowRecovery = true) {
    if (!actual) return;
    const { owner, controller } = beginAuth();
    logoutIntent.current = true; clearProtected(); setBusy(true);
    try { await api.logout(actual.csrf_token, controller.signal); if (ownsAuth(owner, controller)) { logoutIntent.current = false; setPhase('anonymous'); setError('Выход выполнен и подтверждён сервером.'); } }
    catch (e) { if (ownsAuth(owner, controller)) { if (allowRecovery) await recoverMutation(e, true); else { setPhase('uncertain'); setError(message(e)); } } }
    finally { if (ownsAuth(owner, controller)) setBusy(false); authControllers.current.delete(controller); }
  }
  async function rotate() {
    if (!session || busy) return; setBusy(true); const oldExpiry = session.expires_at; const { owner, controller } = beginAuth();
    try { const next = await api.rotate(session.csrf_token, controller.signal); if (!ownsAuth(owner, controller)) return; if (next.expires_at !== oldExpiry) throw new ApiError(502, 'INVALID_RESPONSE'); accept(next, owner, controller); setError('Защита сессии обновлена; срок действия не продлён.'); }
    catch (e) { if (ownsAuth(owner, controller)) await recoverMutation(e); } finally { if (ownsAuth(owner, controller)) setBusy(false); authControllers.current.delete(controller); }
  }
  async function selectBusiness(id: string) {
    if (!session || !workspace) return;
    clearNavigation();
    // A dialog explicitly opened in the Workspace inbox remains in that inbox
    // when the owner first opens business settings.
    if (selected) setWorkspaceDialogSelected(false);
    setBusinessPending(true);
    const owner = ++businessGeneration.current;
    businessControllers.current.forEach(controller => controller.abort());
    businessControllers.current.clear();
    const c = new AbortController();
    businessControllers.current.add(c);
    setSelected(null);
    try {
      const item = await api.business(workspace, id, c.signal);
      if (!c.signal.aborted && owner === businessGeneration.current) setSelected(item);
    } catch (e) {
      if (c.signal.aborted || owner !== businessGeneration.current) return;
      if (e instanceof ApiError && e.status === 401) expireCalendarSession();
      else if (e instanceof ApiError && e.status === 403) denyOwner();
      else setError(e instanceof ApiError && e.status === 404 ? 'Business не найден или недоступен.' : message(e));
    } finally {
      businessControllers.current.delete(c);
      if (owner === businessGeneration.current && !c.signal.aborted) setBusinessPending(false);
    }
  }

  function changeWorkspace(id: string, actor: string) {
    businessGeneration.current++;
    businessControllers.current.forEach(controller => controller.abort());
    businessControllers.current.clear();
    setBusinesses(null);
    setSelected(null);
    setBusinessPending(false);
    setWorkspaceDialogSelected(false);
    clearNavigation();
    lastContext.current = {actor, workspace: id};
    setError('');
    setWorkspace(id);
  }

  function returnToAttention() {
    setReminderTarget(null);
    attentionHeading.current?.focus();
  }

  const inboxExpired = workspaceDialogSelected ? expireCalendarSession : expireAttention;
  const inboxDenied = workspaceDialogSelected ? denyOwner : denyAttention;

  return <Shell title="Business Console">
    <p className="lede">Безопасный LOCAL/TEST доступ к доступным Workspace и Business.</p>
    {(phase === 'checking' || phase === 'recovering') && <section className="panel center" aria-busy="true"><div className="spinner" /><h2>{phase === 'checking' ? 'Проверяем сессию' : 'Уточняем результат'}</h2><p>Защищённые данные пока скрыты.</p></section>}
    {phase === 'uncertain' && <section className="panel alert" role="alert"><h2>Состояние сессии неизвестно</h2><p>{error}</p><button onClick={() => void checkSession(true)}>Проверить снова</button></section>}
    {phase === 'anonymous' && <section className="auth-grid"><div><span className="kicker">SERVER SESSION</span><h2>Вход в консоль</h2><p>Используйте синтетическую учётную запись LOCAL/TEST. Регистрация и восстановление пароля здесь не реализованы.</p></div><form className="panel form" onSubmit={(e) => void login(e)}><label htmlFor="login">Логин</label><input id="login" name="login" autoComplete="username" minLength={3} maxLength={72} required /><label htmlFor="password">Пароль</label><input id="password" name="password" type="password" autoComplete="current-password" minLength={15} maxLength={128} required /><button disabled={busy} type="submit">{busy ? 'Входим…' : 'Войти'}</button>{error && <p className="error" role="alert">{error}</p>}</form></section>}
    {recheckingBusiness && <p role="status">Проверяем сессию…</p>}
    <div hidden={recheckingBusiness}>
    {phase === 'authenticated' && session && <><section className="identity"><div><span className="kicker">ACTIVE SESSION</span><h2>Рабочее пространство</h2><p className="mono">Пользователь {session.user_account_id}</p></div><div className="actions"><button className="secondary" disabled={busy} onClick={() => void rotate()}>Обновить защиту сессии</button><button className="danger" disabled={busy} onClick={() => void finishLogout()}>Выйти</button></div></section><section className="panel"><label htmlFor="workspace">Workspace</label><select id="workspace" value={workspace} onChange={event => changeWorkspace(event.target.value, session.user_account_id)}>{session.memberships.map((m) => <option value={m.workspace_id} key={m.workspace_id}>{m.workspace_id} · {m.role}</option>)}</select>{session.memberships.length === 0 && <p className="empty">Нет доступных memberships.</p>}<p className="muted">Сессия действует до: {session.expires_at} (решение об истечении принимает сервер).</p></section>{error && <p className="banner" role="alert">{error}</p>}<section className="panel"><h2>Business</h2>{businesses === null && workspace && <p role="status">Загружаем список…</p>}{businesses?.length === 0 && <p className="empty">В этом Workspace нет доступных Business.</p>}<div className="cards">{businesses?.map((b) => <button className="business" key={b.id} onClick={() => void selectBusiness(b.id)}><strong>{b.name}</strong><span>{b.status} · v{b.version}</span><span className="mono">{b.id}</span></button>)}</div>{selected && <article className="detail"><span className="kicker">DETAIL</span><h3>{selected.name}</h3><dl><dt>Status</dt><dd>{selected.status}</dd><dt>Version</dt><dd>{selected.version}</dd><dt>Business ID</dt><dd className="mono">{selected.id}</dd></dl>{attention && <a href="#owner-settings">Настройки и состояние</a>}</article>}</section></>}
    {phase === 'authenticated' && ownerBlocked && <section className="panel alert" role="alert"><h2>Нет доступа к данным владельца</h2><p>Подписка, Audit, переписка, изображения и запросы владельцу скрыты до проверки сессии.</p><button onClick={() => void checkSession(true)}>Проверить доступ заново</button></section>}
    <section className={attention ? 'panel owner-calendar' : undefined} aria-labelledby={attention ? 'owner-attention' : undefined}>
      {attention && businessScope && navigationSession && <Fragment key={`${workspace}/${selectedId}`}>
          <h2 id="owner-attention" ref={attentionHeading} tabIndex={-1}>Требует внимания</h2>
          <div role="list" aria-labelledby="owner-attention">
            <ReminderTasks scope={businessScope} actor={navigationSession.user_account_id} expired={expireAttention}
              accessDenied={denyAttention} open={target=>{setWorkspaceDialogSelected(false);setReminderTarget(target);}}/>
            <PaymentReconciliationReview scope={businessScope} expired={expireAttention}
              accessDenied={denyAttention} csrf={navigationSession.csrf_token}/>
          </div>
          <FiscalReceiptTasks scope={businessScope} expired={expireAttention} accessDenied={denyAttention} csrf={navigationSession.csrf_token}/>
      </Fragment>}
      <EscalationsPanel session={navigationSession} workspace={workspace} business={selectedId}
        recover={() => void checkSession(true)} expired={expireAttention} accessDenied={denyAttention}
        accepted={setOwnerDecision} approval={commercialApproval} approvalChanged={setCommercialDecision}/>
    </section>
    {attention && businessScope && navigationSession && <OwnerCalendar key={`${workspace}/${selectedId}`}
      scope={businessScope} csrf={navigationSession.csrf_token} expired={expireAttention} accessDenied={denyAttention}/>}
    <ConfigurationPanel session={ownerSession} workspace={workspace} business={selected} recover={() => void checkSession(true)} expired={expireAttention} accessDenied={denyAttention}
      renderOverview={attention && selected && navigationSession ? settings => <OwnerSettingsOverview
        key={`${navigationSession.user_account_id}/${workspace}/${selected.id}`} workspace={workspace} business={selected}
        expired={expireAttention} accessDenied={denyAttention} {...settings}/> : undefined}/>
    <BillingPanel session={ownerSession} workspace={workspace} recover={() => void checkSession(true)} expired={() => invalidateAuth('Сессия завершена. Войдите снова.')} accessDenied={denyOwner} />
    <DurationCasesPanel session={ownerSession} scope={selected?{workspace,business:selected.id}:null} expired={()=>invalidateAuth('Сессия завершена. Войдите снова.')} />
    <MessagingPanel reminderTarget={reminderTarget} closeReminder={returnToAttention}
      business={workspaceDialogSelected ? undefined : selectedId}
      workspaceDialogOpened={() => setWorkspaceDialogSelected(true)}
      openBusinessInbox={workspaceDialogSelected && businessScope ? () => setWorkspaceDialogSelected(false) : undefined}
      portfolio={(context,canAnalyse,refresh,openMessage)=>{
        const work = !businessScope || context?.business_id === businessScope.business ? context : null;
        return <>
          <IntakePanel approvalOpened={setCommercialApproval} approvalChanged={commercialDecision}
            refresh={refresh} openMessage={openMessage} session={navigationSession}
            scope={work?{workspace,business:work.business_id,conversation:work.conversation_id,client:work.client_id}:null}
            expired={expireAttention} accessDenied={denyAttention} workNavigation={!!businessScope}/>
          <ReferencePortfolio session={inboxSession} workspace={workspace} context={context} canAnalyse={canAnalyse}
            refresh={refresh} recover={()=>void checkSession(true)} expired={inboxExpired} accessDenied={inboxDenied}/>
        </>;
      }}
      session={inboxSession} workspace={workspace} ownerDecision={ownerDecision}
      recover={() => void checkSession(true)} expired={inboxExpired} accessDenied={inboxDenied} />
    </div>
  </Shell>;
}

function Ops() {
  const [state, setState] = useState<'checking' | 'ok' | 'bad'>('checking');
  useEffect(() => { const c = new AbortController(); const timer = setTimeout(() => c.abort(), 5000); void fetch('/health/ready', { signal: c.signal }).then(async (r) => { const v: unknown = await r.json(); setState(r.ok && typeof v === 'object' && v !== null && 'status' in v && v.status === 'ok' && 'component' in v && v.component === 'database' ? 'ok' : 'bad'); }).catch(() => setState('bad')).finally(() => clearTimeout(timer)); return () => { clearTimeout(timer); c.abort(); }; }, []);
  return <Shell title="Platform Operations"><section className="panel notice"><h2>Техническая shell</h2><p>Business-сессия не предоставляет операторских прав. Tenant-данные и privileged actions здесь отсутствуют.</p></section><section className="panel"><h2>Readiness backend</h2><p role="status">{state === 'checking' ? 'Проверка…' : state === 'ok' ? 'Проверка готовности пройдена' : 'Сервис недоступен или не готов'}</p></section></Shell>;
}
function Shell({ title, children }: { title: string; children: React.ReactNode }) { return <main><header><div><span className="eyebrow">AI SERVICE MANAGER</span><span className="badge">LOCAL / TEST</span></div><h1>{title}</h1></header><nav aria-label="Разделы"><a href="/">Business Console</a><a href="/ops/">Platform Operations</a></nav>{children}<footer>Ограниченный LOCAL/TEST preview — не production CRM.</footer></main>; }
