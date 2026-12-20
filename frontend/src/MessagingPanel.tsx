import { HumanContextPanel, type HumanContextIntent } from './HumanContextPanel';
import { FormEvent, ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Session } from './api';
import { EscalationContext } from './escalation-api';
import type { EscalationSource } from './EscalationsPanel';
import { ConversationControl, ControlIntent } from './ConversationControl';
import { Connection, Conversation, Message, MessagingError, PortfolioMessage, ReadGrant, SendBody, SendReceipt, exactManualText, messagingApi, currentImageEligible, currentPortfolioEligible, connectionState } from './messaging-api';
import { PortfolioError, portfolioApi } from './portfolio-api';
import { clientLabel } from './owner-calendar-api';
import type { ReminderTarget } from './ReminderTasks';

type Intent = { readonly actor: string; readonly workspace: string; readonly conversation: string; readonly body: SendBody; readonly key: string; phase: 'sending' | 'uncertain' | 'confirmed' | 'conflict'; ambiguous: boolean; failedSession: Session; receipt?: SendReceipt };
type Collection<T> = { items: T[] | null; cursor: string | null; busy: boolean; error: string };
export type OpenMessage = (messageId: string, signal: AbortSignal) => void;
type MessageTarget = { messageId: string; conversation: string; epoch: number; signal: AbortSignal };
type ImageView = { message: string; version: string; busy: boolean; grant: ReadGrant | null; error: string; source?: AbortSignal };
type PortfolioImageView = { message: string; source: string; busy: boolean; url: string | null; error: string };
type View = { generation: number; connections: Collection<Connection>; conversations: Collection<Conversation>; messages: Collection<Message>; selected: string; draft: string; notice: string; denied: boolean; image: ImageView | null; portfolioImage: PortfolioImageView | null; receipt: SendReceipt | null };
const empty = <T,>(): Collection<T> => ({ items: null, cursor: null, busy: false, error: '' });
const blank = (generation: number): View => ({ generation, connections: empty(), conversations: empty(), messages: empty(), selected: '', draft: '', notice: '', denied: false, image: null, portfolioImage: null, receipt: null });
const portfolioSource = (m: PortfolioMessage) => [m.version,m.portfolio.item_id,m.portfolio.revision_id,m.portfolio.asset_id,m.portfolio.asset_version_id,m.portfolio.source_sha256].join(':');
const deliveryState: Record<NonNullable<Message['delivery']>['status'], string> = { PENDING: 'В очереди', DISPATCHING: 'Отправка начата', SENT: 'Канал принял', FAILED: 'Отправка отклонена', UNKNOWN: 'Результат неизвестен — повтора нет' };
const failure = (e: unknown) => e instanceof MessagingError && e.code === 'BILLING_STATE_UNAVAILABLE' ? `Состояние подписки недоступно: ${e.stateReason}.` : e instanceof MessagingError && e.code === 'RATE_LIMITED' ? 'Слишком много запросов. Повторите позже.' : e instanceof MessagingError && e.code === 'INVALID_REQUEST' ? 'Страница недоступна. Обновите список с начала.' : 'Не удалось получить данные. Повторите чтение.';
const unavailableSource = 'Исходное сообщение изменилось или недоступно. Обновите запрос.';
function merge<T extends { created_at: string }>(old: T[], next: T[], id: (v: T) => string): T[] {
  // Later projections replace delivery/file state. Compare exact wire timestamps,
  // not Date milliseconds or provider occurred_at.
  return [...new Map([...old, ...next].map(v => [id(v), v])).values()].sort((a, b) => a.created_at === b.created_at ? (id(a) < id(b) ? 1 : id(a) > id(b) ? -1 : 0) : a.created_at < b.created_at ? 1 : -1);
}

async function readMessages(workspace: string, conversation: string, cursor: string | null, signal: AbortSignal, messageId?: string) {
  const items: Message[] = [], visited = new Set<string | null>();
  let nextCursor = cursor, found: boolean;
  do {
    if (visited.has(nextCursor)) throw new MessagingError(422, 'INVALID_REQUEST');
    visited.add(nextCursor);
    const page = await messagingApi.messages(workspace, conversation, nextCursor, signal);
    signal.throwIfAborted();
    items.push(...page.items);
    nextCursor = page.next_cursor;
    found = !messageId || page.items.some(item => item.message_id === messageId);
  } while (!found && nextCursor !== null);
  return { items, nextCursor, found };
}

async function readSourceConversation(target: EscalationSource, signal: AbortSignal) {
  const { workspace, conversation, client } = target.context;
  const visited = new Set<string | null>();
  let cursor: string | null = null;
  do {
    if (visited.has(cursor)) throw new MessagingError(422, 'INVALID_REQUEST');
    visited.add(cursor);
    const page = await messagingApi.conversations(workspace, cursor, signal);
    signal.throwIfAborted();
    const row = page.items.find(item => item.conversation_id === conversation);
    if (row) return row.business_id === target.business && row.client_id === client ? row : null;
    cursor = page.next_cursor;
  } while (cursor !== null);
  return null;
}

// Page lifetime includes login/recovery. No storage, polling, or write on mount.
type Props = {
  session: Session | null; workspace: string; business?: string;
  recover: () => void; expired: () => void; accessDenied?: () => void;
  ownerDecision?: EscalationContext | null; reminderTarget?: ReminderTarget | null; closeReminder?: () => void;
  escalationSource?: EscalationSource | null;
  workspaceDialogOpened?: () => void; openBusinessInbox?: () => void;
  portfolio?: (context: Pick<Conversation, 'business_id'|'client_id'|'conversation_id'> | null,
    canAnalyse: boolean, refresh: number, openMessage: OpenMessage) => ReactNode;
};

export function MessagingPanel({ session, workspace, business, recover, expired, accessDenied, ownerDecision,
  reminderTarget, closeReminder, escalationSource, workspaceDialogOpened, openBusinessInbox, portfolio }: Props) {
  const owner = !!session && !!workspace && session.memberships.some(m => m.workspace_id === workspace && m.role === 'OWNER');
  const scope = useRef({ session, workspace, business, owner, generation: 0 });
  const selection = useRef({ id: '', epoch: 0 });
  const drafts = useRef(new Map<string, string>());
  const openedReminder = useRef<ReminderTarget | null>(null);
  if (scope.current.session !== session || scope.current.workspace !== workspace || scope.current.business !== business || scope.current.owner !== owner) {
    scope.current = { session, workspace, business, owner, generation: scope.current.generation + 1 };
    selection.current = { id: '', epoch: selection.current.epoch + 1 };
    drafts.current.clear();
  }
  const generation = scope.current.generation;
  const [stored, setView] = useState<View>(() => blank(generation));
  const view = stored.generation === generation ? stored : blank(generation);
  const imageState = useRef(view.image);
  imageState.current = view.image;
  const messagesState = useRef(view.messages.items);
  messagesState.current = view.messages.items;
  const messageList = useRef<HTMLOListElement>(null);
  const [messageTarget, setMessageTarget] = useState<MessageTarget | null>(null);
  const [openedSource, setOpenedSource] = useState<{ target: EscalationSource; conversation: Conversation; epoch: number } | null>(null);
  const intent = useRef<Intent | null>(null);
  const humanIntent=useRef<HumanContextIntent|null>(null);
  const [nativeRefresh,setNativeRefresh]=useState(0);
  const [portfolioRefresh,refreshPortfolio]=useState(0);
  const controlIntent = useRef<ControlIntent | null>(null);
  const [controlRefresh, refreshControl] = useState(0);
  const [, redraw] = useState(0);
  const alive = useRef(true), denied = useRef(-1);
  const controllers = useRef(new Set<AbortController>());
  const historyRequest = useRef<AbortController | null>(null);
  const portfolioObjectUrl = useRef<string | null>(null), portfolioRequest = useRef<AbortController | null>(null);
  const sequence = useRef({ connections: 0, conversations: 0, messages: 0, image: 0, portfolioImage: 0 });
  const reading = useRef({ connections: false, conversations: false, messages: false });
  const current = () => alive.current && scope.current.generation === generation && scope.current.owner && denied.current !== generation;
  const inConversation = (id: string, epoch: number) => current() && selection.current.id === id && selection.current.epoch === epoch;
  const update = (patch: Partial<View>) => {
    if (!current()) return;
    if (patch.draft !== undefined) {
      if (patch.draft) drafts.current.set(selection.current.id, patch.draft);
      else drafts.current.delete(selection.current.id);
    }
    setView(v => ({ ...(v.generation === generation ? v : blank(generation)), ...patch }));
  };
  const changed = () => redraw(n => n + 1);
  const controller = () => { const c = new AbortController(); controllers.current.add(c); return c; };
  const sameActor = (p: Pick<Intent, 'actor' | 'workspace'>) => p.actor === session?.user_account_id && p.workspace === workspace;
  const matching = !!intent.current && sameActor(intent.current) && intent.current.conversation === view.selected;
  function interruptSend() {
    if (intent.current?.phase === 'sending') { intent.current.phase = 'uncertain'; intent.current.ambiguous = true; changed(); }
  }
  function clearPortfolioImage(render = true) {
    sequence.current.portfolioImage++;
    portfolioRequest.current?.abort(); portfolioRequest.current = null;
    if (portfolioObjectUrl.current !== null) { URL.revokeObjectURL(portfolioObjectUrl.current); portfolioObjectUrl.current = null; }
    if (render) update({ portfolioImage: null });
  }
  function authorization(e: unknown): boolean {
    if (!(e instanceof MessagingError)) return false;
    if ([401,403].includes(e.status)) { clearPortfolioImage(); sequence.current.image++; update({ image: null }); }
    if (e.status === 401 && e.code === 'SESSION_REQUIRED') { interruptSend(); expired(); return true; }
    if (e.status === 403 && e.code === 'CSRF_REJECTED') { interruptSend(); recover(); return true; }
    if (e.status === 403) {
      interruptSend(); denied.current = generation;
      controllers.current.forEach(c => c.abort());
      setView({ ...blank(generation), denied: true });
      accessDenied?.();
      return true;
    }
    return false;
  }
  async function list(kind: 'connections' | 'conversations', cursor: string | null = null) {
    if (!current() || reading.current[kind]) return;
    reading.current[kind] = true;
    const seq = ++sequence.current[kind], c = controller();
    const selectedEpoch = selection.current.epoch;
    setView(v => ({ ...v, [kind]: { ...(cursor === null ? empty() : v[kind]), busy: true, error: '' } }));
    try {
      const page = await messagingApi[kind](workspace, cursor, c.signal);
      if (!current() || seq !== sequence.current[kind]) return;
      const items = page.items.filter(item => !business || item.business_id === business);
      setView(v => {
        if (kind === 'connections') {
          return { ...v, connections: { items: merge(cursor === null ? [] : v.connections.items ?? [], items as Connection[], x => x.connection_id), cursor: page.next_cursor, busy: false, error: '' } };
        }
        return { ...v, conversations: { items: merge(cursor === null ? [] : v.conversations.items ?? [], items as Conversation[], x => x.conversation_id), cursor: page.next_cursor, busy: false, error: '' } };
      });
      if (kind === 'conversations' && !selection.current.id && selection.current.epoch === selectedEpoch && items.length) {
        const conversations = items as Conversation[];
        const p = intent.current ?? controlIntent.current ?? humanIntent.current;
        const original = p && sameActor(p) ? conversations.find(v => v.conversation_id === p.conversation) : undefined;
        choose((original ?? conversations[0]).conversation_id);
      }
    } catch (e) {
      if (!current() || seq !== sequence.current[kind]) return;
      if (!authorization(e)) setView(v => ({ ...v, [kind]: { ...v[kind], busy: false, error: failure(e) } }));
    } finally { controllers.current.delete(c); if (current() && seq === sequence.current[kind]) reading.current[kind] = false; }
  }
  async function history(id = selection.current.id, cursor: string | null = null, target?: MessageTarget) {
    if (!current() || !id || reading.current.messages || intent.current?.phase === 'sending' || target?.signal.aborted) return;
    // Only a read begun after acceptance may finish receipt recovery.
    const confirmed = intent.current?.phase === 'confirmed' ? intent.current : null;
    const epoch = selection.current.epoch, seq = ++sequence.current.messages, c = controller();
    historyRequest.current = c;
    const isCurrentRead = () => inConversation(id, epoch) && seq === sequence.current.messages;
    const abort = () => {
      c.abort();
      if (isCurrentRead()) {
        reading.current.messages = false;
        setView(v => ({ ...v, messages: { ...v.messages, busy: false } }));
      }
    };
    target?.signal.addEventListener('abort', abort, { once: true });
    reading.current.messages = true;
    if (cursor === null) { sequence.current.image++; clearPortfolioImage(); update({ image: null }); }
    setView(v => ({ ...v, messages: { ...(cursor === null ? empty<Message>() : v.messages), busy: true, error: '' } }));
    try {
      const {items, nextCursor, found} = await readMessages(workspace, id, cursor, c.signal, target?.messageId);
      if (!isCurrentRead() || c.signal.aborted) return;
      const error = found ? '' : 'Сообщение не найдено в истории.';
      setView(v => ({ ...v, messages: { items: merge(cursor === null ? [] : v.messages.items ?? [], items, x => x.message_id), cursor: nextCursor, busy: false, error } }));
      if (target) {
        if (!found) setMessageTarget(value => value === target ? null : value);
        return;
      }
      refreshPortfolio(n => n + 1);
      const p = intent.current;
      if (p && p === confirmed && p.phase === 'confirmed' && sameActor(p) && p.conversation === id) {
        update({ receipt: p.receipt!, notice: 'Намерение принято. Доставка показана по текущей истории.', draft: '' });
        intent.current = null; changed();
      }
    } catch (e) {
      if (!isCurrentRead() || c.signal.aborted) return;
      if (target) setMessageTarget(value => value === target ? null : value);
      if (!authorization(e)) setView(v => ({ ...v, messages: { ...v.messages, busy: false, error: failure(e) } }));
    } finally {
      target?.signal.removeEventListener('abort', abort);
      controllers.current.delete(c);
      if (historyRequest.current === c) historyRequest.current = null;
      if (isCurrentRead()) reading.current.messages = false;
    }
  }
  const openMessage: OpenMessage = (messageId, signal) => {
    const { id: conversation, epoch } = selection.current;
    if (current() && conversation && !signal.aborted) setMessageTarget({ messageId, conversation, epoch, signal });
  };
  const sendPhase = intent.current?.phase;
  useLayoutEffect(() => {
    if (!messageTarget) return;
    const { messageId, conversation, epoch, signal } = messageTarget;
    if (signal.aborted || !inConversation(conversation, epoch) || view.selected !== conversation) {
      setMessageTarget(null);
      return;
    }
    const row = document.getElementById(`message-${messageId}`);
    if (row && messageList.current?.contains(row)) {
      row.focus({ preventScroll: true });
      row.scrollIntoView?.({ block: 'center' });
      setMessageTarget(null);
    } else if (!view.messages.busy && sendPhase !== 'sending') {
      if (view.messages.cursor) void history(conversation, view.messages.cursor, messageTarget);
      else {
        setMessageTarget(null);
        setView(v => ({ ...v, messages: { ...v.messages, error: 'Сообщение не найдено в истории.' } }));
      }
    }
  }, [messageTarget, generation, view.selected, view.messages, sendPhase]);
  function choose(id: string, loadHistory = true) {
    if (!current() || (loadHistory && selection.current.id === id)) return;
    interruptSend();
    clearPortfolioImage();
    historyRequest.current?.abort();
    selection.current = { id, epoch: selection.current.epoch + 1 };
    sequence.current.messages++; sequence.current.image++; reading.current.messages = false;
    update({ selected: id, messages: empty(), image: null, draft: drafts.current.get(id) ?? '', notice: '', receipt: null });
    if (loadHistory) void history(id);
  }
  useEffect(() => {
    alive.current = true; interruptSend();
    setView(blank(generation));
    reading.current = { connections: false, conversations: false, messages: false };
    if (owner) { void list('connections'); void list('conversations'); }
    return () => { alive.current = false; clearPortfolioImage(false); controllers.current.forEach(c => c.abort()); controllers.current.clear(); };
  }, [generation]);

  useEffect(() => {
    const target = escalationSource;
    if (!target || target.signal.aborted || !current() || target.actor !== session?.user_account_id) return;
    if (target.context.workspace !== workspace || (business && target.business !== business)) {
      target.finish(unavailableSource);
      return;
    }
    const c = new AbortController();
    const active = () => current() && !c.signal.aborted;
    const abort = () => {
      c.abort();
      if (!current()) return;
      setOpenedSource(value => value?.target === target ? null : value);
      setView(v => v.image?.source === target.signal ? {...v, image:null} : v);
    };
    target.signal.addEventListener('abort', abort, {once:true});
    async function open(source: EscalationSource) {
      try {
        const conversation = await readSourceConversation(source, c.signal);
        if (!active()) return;
        if (!conversation) { source.finish(unavailableSource); return; }
        const id = conversation.conversation_id;
        const {items, nextCursor} = await readMessages(workspace, id, null, c.signal, source.messageId);
        if (!active()) return;
        const message = items.find(row => row.message_id === source.messageId);
        const verified = await source.verify(message, c.signal);
        if (!active()) return;
        if (!verified || !message) { source.finish(unavailableSource); return; }
        if (message.current.content_type === 'PHOTO' && !currentImageEligible(message)) {
          source.finish('Исходное изображение недоступно. Обновите запрос.');
          return;
        }
        if (intent.current?.phase === 'sending') {
          source.finish('Дождитесь результата отправки и откройте исходное сообщение снова.');
          return;
        }
        choose(id, false);
        setView(v => ({...v,
          conversations: {...v.conversations, items:merge(v.conversations.items ?? [], [conversation], row => row.conversation_id)},
          messages: {items:merge([], items, row => row.message_id), cursor:nextCursor, busy:false, error:''},
        }));
        setOpenedSource({target:source, conversation, epoch:selection.current.epoch});
        openMessage(source.messageId, c.signal);
        refreshPortfolio(n => n + 1);
        source.finish();
      } catch (e) {
        if (active() && !authorization(e)) source.finish(unavailableSource);
      }
    }
    void open(target);
    return () => { c.abort(); target.signal.removeEventListener('abort', abort); };
  }, [escalationSource, generation]);

  const activeSource = openedSource && openedSource.target === escalationSource && !openedSource.target.signal.aborted
    && inConversation(openedSource.conversation.conversation_id, openedSource.epoch) ? openedSource : null;

  useEffect(() => {
    if (reminderTarget) choose(reminderTarget.conversation);
  }, [reminderTarget, generation]);
  useLayoutEffect(() => {
    const previous = openedReminder.current;
    openedReminder.current = reminderTarget ?? null;
    if (!reminderTarget && !escalationSource && previous?.conversation === selection.current.id) choose('');
  }, [reminderTarget]);
  const activeReminder = reminderTarget?.conversation === view.selected ? reminderTarget : null;
  useLayoutEffect(() => {
    if (!activeReminder) return;
    const id = `conversation-${activeReminder.conversation}`;
    const panel = document.getElementById(id);
    if (!panel) return;
    const url = new URL(window.location.href);
    url.hash = id;
    window.history.replaceState(window.history.state, '', url);
    panel.focus();
    return () => {
      const currentUrl = new URL(window.location.href);
      if (currentUrl.hash === url.hash) {
        currentUrl.hash = '';
        window.history.replaceState(window.history.state, '', currentUrl);
      }
    };
  }, [activeReminder]);

  async function send(p: Intent) {
    const id = selection.current.id, epoch = selection.current.epoch;
    if (!session || !current() || reading.current.messages || !sameActor(p) || p.conversation !== id || intent.current !== p || p.phase === 'sending' || p.phase === 'confirmed' || p.phase === 'conflict') return;
    p.phase = 'sending'; p.failedSession = session; changed(); update({ notice: '' });
    const c = controller();
    try {
      const receipt = await messagingApi.send(workspace, id, p.body, p.key, session.csrf_token, c.signal);
      if (!inConversation(id, epoch) || intent.current !== p) return;
      p.phase = 'confirmed'; p.receipt = Object.freeze(receipt); changed();
      update({ receipt, draft: '', notice: 'Намерение принято сервером. Это ещё не доставка.' });
      refreshControl(n => n + 1);
      setNativeRefresh(n => n + 1);
      // The receipt is final even if this read fails. Never put the GET in the
      // POST recovery catch: only reads may follow a valid 202.
      void history(id);
    } catch (e) {
      if (!inConversation(id, epoch) || intent.current !== p) return;
      p.phase = 'uncertain'; changed();
      if (e instanceof MessagingError && e.code === 'IDEMPOTENCY_KEY_CONFLICT') {
        p.phase = 'conflict'; update({ notice: 'Конфликт ключа. Повтор исходного ответа остановлен.' }); return;
      }
      if (e instanceof MessagingError && [401,403].includes(e.status)) {
        p.ambiguous = true;
        if (authorization(e)) return;
      }
      const definitive = e instanceof MessagingError && [404,409,413,415,422,429].includes(e.status);
      if (definitive && !p.ambiguous) {
        intent.current = null; changed();
        update({ draft: p.body.text, notice: e.code === 'NOT_ALLOWED' ? 'Сервер не разрешил новый ответ. Черновик сохранён.' : 'Запрос отклонён. Проверьте черновик перед новой отправкой.' });
      } else {
        p.ambiguous = true;
        update({ notice: e instanceof MessagingError && e.code === 'BILLING_STATE_UNAVAILABLE' ? failure(e) : definitive ? 'Эта попытка отклонена; результат прежней попытки всё ещё неизвестен.' : '' });
      }
    } finally { controllers.current.delete(c); }
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!session || !current() || intent.current || controlIntent.current || humanIntent.current || !view.selected || reading.current.messages) return;
    try { exactManualText(view.draft); } catch { update({ notice: 'Введите 1–4096 символов Unicode: не только пробелы, без NUL и одиночных суррогатов.' }); return; }
    const p: Intent = { actor: session.user_account_id, workspace, conversation: view.selected, body: Object.freeze({ text: view.draft }), key: crypto.randomUUID(), phase: 'uncertain', ambiguous: false, failedSession: session };
    intent.current = p; void send(p);
  }
  function discard() {
    const discarded = intent.current;
    if (discarded?.phase === 'sending' && matching) return;
    if (discarded && sameActor(discarded)) drafts.current.delete(discarded.conversation);
    intent.current = null; changed();
    update({ ...(matching ? {draft:''} : {}), notice: 'Намерение завершено без повтора. Это не отменяет возможную серверную команду.' });
  }
  async function openImage(message: Message) {
    if (!session || !current() || !currentImageEligible(message) || !message.file) return;
    const id = selection.current.id, epoch = selection.current.epoch, seq = ++sequence.current.image, c = controller();
    const source = activeSource?.target.messageId === message.message_id ? activeSource.target : null;
    const signal = source ? AbortSignal.any([c.signal, source.signal]) : c.signal;
    const file = message.file.file_id;
    const image = { message: message.message_id, version: message.version, source: source?.signal };
    const eligible = () => !signal.aborted && inConversation(id, epoch) && seq === sequence.current.image
      && messagesState.current?.some(m => m.conversation_id === id && m.message_id === message.message_id
        && m.version === message.version && m.file?.file_id === file && currentImageEligible(m));
    update({ image: { ...image, busy: true, grant: null, error: '' } });
    try {
      if (source) {
        const verified = await source.verify(message, signal);
        if (!eligible()) return;
        if (!verified) {
          update({ image: { ...image, busy: false, grant: null, error: unavailableSource } });
          return;
        }
      }
      const grant = await messagingApi.grant(workspace, id, message.message_id, file, session.csrf_token, signal);
      if (!eligible()) return;
      const fresh = Date.parse(grant.expires_at) > Date.now();
      update({ image: { ...image, busy: false, grant: fresh ? grant : null, error: fresh ? '' : 'Ссылка истекла. Запросите доступ снова.' } });
    } catch (e) {
      if (!eligible()) return;
      if (!authorization(e)) update({ image: { ...image, busy: false, grant: null, error: 'Изображение недоступно. Можно запросить доступ снова.' } });
    } finally { controllers.current.delete(c); }
  }
  async function openPortfolioImage(message: PortfolioMessage) {
    const selected = view.conversations.items?.find(c => c.conversation_id === selection.current.id);
    if (!session || !current() || !selected || !currentPortfolioEligible(message)) return;
    clearPortfolioImage();
    const id = selection.current.id, epoch = selection.current.epoch, seq = sequence.current.portfolioImage, source = portfolioSource(message), c = controller();
    portfolioRequest.current = c;
    const eligible = () => inConversation(id, epoch) && seq === sequence.current.portfolioImage && messagesState.current?.some(m => currentPortfolioEligible(m) && m.message_id === message.message_id && portfolioSource(m) === source);
    update({ portfolioImage: { message: message.message_id, source, busy: true, url: null, error: '' } });
    try {
      const blob = await portfolioApi.preview(workspace, selected.business_id, { asset: message.portfolio.asset_id, version: message.portfolio.asset_version_id }, c.signal);
      if (!eligible()) return;
      const url = URL.createObjectURL(blob);
      portfolioObjectUrl.current = url;
      update({ portfolioImage: { message: message.message_id, source, busy: false, url, error: '' } });
    } catch (e) {
      if (!eligible()) return;
      if (e instanceof PortfolioError && authorization(new MessagingError(e.status, e.code))) return;
      clearPortfolioImage(false);
      update({ portfolioImage: { message: message.message_id, source, busy: false, url: null, error: 'Источник портфолио недоступен. Обновите сообщения перед новым чтением.' } });
    } finally { controllers.current.delete(c); if (portfolioRequest.current === c) portfolioRequest.current = null; }
  }
  useEffect(() => {
    const image = view.portfolioImage;
    if (image && !view.messages.items?.some(m => currentPortfolioEligible(m) && m.message_id === image.message && portfolioSource(m) === image.source)) clearPortfolioImage();
  }, [view.messages.items, generation]);
  const grant = view.image?.grant;
  useEffect(() => {
    if (!grant) return;
    const id = selection.current.id, epoch = selection.current.epoch, seq = sequence.current.image;
    const timer = setTimeout(() => {
      if (inConversation(id, epoch) && seq === sequence.current.image) setView(v => ({ ...v, image: v.image ? { ...v.image, grant: null, error: 'Ссылка истекла. Запросите доступ снова.' } : null }));
    }, Math.min(60000, Math.max(0, Date.parse(grant.expires_at) - Date.now())));
    return () => clearTimeout(timer);
  }, [grant, generation]);

  const p = intent.current, detached = p && (!matching || !owner || view.denied);
  const selected = view.conversations.items?.find(c => c.conversation_id === view.selected) ?? activeSource?.conversation;
  return <HumanContextPanel session={owner && !view.denied ? session : null} context={selected ? {workspace,conversation:selected.conversation_id,client:selected.client_id}:null}
    intent={humanIntent} blocked={()=>!!intent.current||!!controlIntent.current} refresh={nativeRefresh} accepted={()=>{refreshControl(n=>n+1);void history();}}
    recover={()=>{clearPortfolioImage();interruptSend();recover();}} expired={()=>{clearPortfolioImage();interruptSend();expired();}} accessDenied={()=>{authorization(new MessagingError(403,'ACCESS_DENIED'));}}>
    {(humanContext,contextPending,humanState)=><ConversationControl humanState={humanState} contextChanged={()=>setNativeRefresh(n=>n+1)} session={owner && !view.denied ? session : null} context={selected ? { workspace, conversation: selected.conversation_id, client: selected.client_id } : null}
    intent={controlIntent} manualPending={() => !!intent.current||!!humanIntent.current} refresh={controlRefresh} accepted={() => {setNativeRefresh(n=>n+1);void history();}}
    recover={() => { clearPortfolioImage(); interruptSend(); recover(); }} expired={() => { clearPortfolioImage(); interruptSend(); expired(); }} accessDenied={() => { authorization(new MessagingError(403,'ACCESS_DENIED')); }}>
    {(control, controlPending) => <>
    {detached && <section className="panel alert" aria-label="Незавершённый ответ"><p role="status">В прежнем контексте осталось намерение ответа. Оно не переносится и не отправляется в этом контексте.</p><button onClick={discard}>Завершить ответ без повтора</button></section>}
    {owner && (view.denied ? <section className="panel alert" role="alert"><h2>Нет доступа к переписке</h2><p>История и изображения скрыты.</p><button onClick={recover}>Проверить доступ к переписке</button></section> : <section className="panel messaging" aria-label="Переписка">
      <div className="billing-heading"><div><span className="kicker">OWNER</span><h2>Переписка</h2></div>
        {openBusinessInbox&&<button type="button" className="secondary" onClick={() => {
          escalationSource?.close();
          openBusinessInbox();
        }}>Диалоги выбранного бизнеса</button>}
      </div>
      <section aria-label="Подключения"><div className="billing-heading"><h3>Подключения</h3><button className="secondary" disabled={view.connections.busy} onClick={() => void list('connections')}>Обновить подключения</button></div>
        <p className="muted">Это наблюдение. Права, окно ответа и разрешение на отправку проверяются сервером заново.</p>
        {view.connections.busy && <p role="status">Загружаем подключения…</p>}{view.connections.error && <p role="alert">{view.connections.error}</p>}
        {view.connections.items?.length === 0 && <p>Подключений нет.</p>}
        <ul className="connection-list">{view.connections.items?.map(c => <li key={c.connection_id} data-testid={`connection-${c.connection_id}`}><strong>{c.provider === 'CONTROLLED' ? 'CONTROLLED · LOCAL/TEST' : 'Telegram'} · {connectionState[c.state]}</strong><span className="mono">{c.connection_id}</span><small>Наблюдение: {c.observed_at ?? 'Нет отметки Telegram'}</small></li>)}</ul>
        {view.connections.cursor && <button disabled={view.connections.busy} onClick={() => void list('connections', view.connections.cursor)}>Ещё подключения</button>}
      </section>
      <div className="messaging-columns"><section aria-label="Диалоги"><div className="billing-heading"><h3>Диалоги</h3><button className="secondary" disabled={view.conversations.busy} onClick={() => void list('conversations')}>Обновить диалоги</button></div>
        {view.conversations.busy && <p role="status">Загружаем диалоги…</p>}{view.conversations.error && <p role="alert">{view.conversations.error}</p>}
        {view.conversations.items?.length === 0 && <p>{view.conversations.cursor ? 'На этой странице нет диалогов выбранного бизнеса.' : 'Диалогов пока нет.'}</p>}
        <ul className="conversation-list">{view.conversations.items?.map(c => <li key={c.conversation_id}><button className="secondary" aria-pressed={view.selected === c.conversation_id} data-testid={`conversation-${c.conversation_id}`} onClick={() => {
          escalationSource?.close();
          if (!business) workspaceDialogOpened?.();
          choose(c.conversation_id);
        }}>{clientLabel(c.client_id)}<small>Диалог от <time dateTime={c.created_at}>{new Date(c.created_at).toLocaleString('ru-RU')}</time></small></button></li>)}</ul>
        {view.conversations.cursor && <button disabled={view.conversations.busy} onClick={() => void list('conversations', view.conversations.cursor)}>Ещё диалоги</button>}
      </section>
      <section aria-label="История сообщений" id={view.selected ? `conversation-${view.selected}` : undefined} tabIndex={-1}><div className="billing-heading"><h3>История сообщений</h3><button className="secondary" disabled={!view.selected || view.messages.busy || p?.phase === 'sending'} onClick={() => void history()}>Обновить сообщения</button></div>
        {activeReminder && <div className="notice">
          <p className="mono">{clientLabel(activeReminder.client)}</p>
          <p>{activeReminder.reason}</p>
          <button type="button" className="secondary" onClick={closeReminder}>Вернуться к задачам</button>
        </div>}
        {!view.selected && <p>Выберите диалог.</p>}
        {selected && <p className="muted">Окно ответа: {selected.reply_window_expires_at ?? 'Нет отметки Telegram'}. Текущее разрешение проверяет сервер.</p>}
        {control}{humanContext}
        {portfolio?.(selected && view.messages.items !== null ? {business_id:selected.business_id,client_id:selected.client_id,conversation_id:selected.conversation_id} : null, !view.messages.busy && !controlPending && !contextPending && !intent.current && humanState?.control_mode === 'AI' && (humanState.policy === 'OFF_UNUSED' ? humanState.context_blockers.every(b => b === 'POLICY_INACTIVE') : humanState.policy === 'ON' && humanState.context_blockers.length === 0), portfolioRefresh, openMessage)}
        {ownerDecision?.workspace===workspace&&ownerDecision.conversation===selected?.conversation_id&&ownerDecision.client===selected.client_id&&<p role="status" className="notice">По этому диалогу сохранено внутреннее решение владельца. Обновите сообщения и режим перед следующим действием; решение не является отправкой клиенту.</p>}
        {view.messages.busy && <p role="status">Загружаем сообщения…</p>}{view.messages.error && <p role="alert">{view.messages.error}</p>}
        {view.messages.items?.length === 0 && <p>Сообщений пока нет.</p>}
        <ol ref={messageList} className="message-list">{view.messages.items?.map(m => <li key={m.message_id} id={`message-${m.message_id}`} data-testid={`message-${m.message_id}`} tabIndex={-1}><article>
          <strong>{m.direction === 'INBOUND' ? 'Входящее' : 'Исходящее'}</strong><time dateTime={m.occurred_at}>{m.occurred_at}</time>
          {m.current.changed && <p className="muted">Изменено</p>}
          {m.current.state === 'DELETED' && <p>Сообщение удалено.</p>}
          {m.current.state === 'ORDER_UNCERTAIN' && <p>Актуальное содержимое неизвестно.</p>}
          {m.current.state === 'UNSUPPORTED_CONTENT' && <p>Новое содержимое не поддерживается.</p>}
          {m.current.text !== null && <p className="message-text">{m.current.text}</p>}
          {m.current.image_availability === 'MEDIA_REPLACED_UNAVAILABLE' && <p>Фото заменено, новое изображение недоступно.</p>}
          {m.current.image_availability === 'ORIGINAL_NOT_FETCHED' && <p>Исходное фото не было загружено.</p>}
          {m.delivery && <p className="delivery" role="status">{deliveryState[m.delivery.status]}{m.delivery.error_code && ` · ${m.delivery.error_code}`}</p>}
          {m.content_type === 'PORTFOLIO_PHOTO' && <div className="message-image portfolio-message-image">
            <p className="muted">Фото из портфолио · работа <span className="mono">{m.portfolio.item_id.slice(0,8)}</span> · редакция <span className="mono">{m.portfolio.revision_id.slice(0,8)}</span></p>
            {m.current.image_availability === 'PORTFOLIO_UNAVAILABLE' && <p>Источник портфолио недоступен.</p>}
            {currentPortfolioEligible(m) && <button className="secondary" disabled={view.portfolioImage?.message === m.message_id && view.portfolioImage.busy} onClick={() => void openPortfolioImage(m)}>Посмотреть фото из портфолио</button>}
            {currentPortfolioEligible(m) && view.portfolioImage?.message === m.message_id && view.portfolioImage.source === portfolioSource(m) && <>
              {view.portfolioImage.busy && <p role="status">Проверяем доступ к источнику портфолио…</p>}
              {view.portfolioImage.error && <p role="alert">{view.portfolioImage.error}</p>}
              {view.portfolioImage.url && <img src={view.portfolioImage.url} alt="Работа из портфолио в исходящем сообщении" referrerPolicy="no-referrer" onError={() => { if (current() && portfolioObjectUrl.current === view.portfolioImage?.url) { clearPortfolioImage(false); update({ portfolioImage: {message:m.message_id,source:portfolioSource(m),busy:false,url:null,error:'Источник портфолио не загрузился. Обновите сообщения перед новым чтением.'} }); } }} />}
            </>}
          </div>}
          {m.file && m.current.state === 'VISIBLE' && m.current.content_type === 'PHOTO' && m.current.image_availability.startsWith('ORIGINAL_') && <div className="message-image">
            {m.file.status === 'PENDING' && <p>Изображение загружается.</p>}
            {m.file.status === 'FAILED' && <p>Изображение недоступно · {m.file.error_code}</p>}
            {currentImageEligible(m) && <><p>{m.file.manifest!.mime_type} · {m.file.manifest!.width} × {m.file.manifest!.height} · {m.file.manifest!.size_bytes} байт</p><button className="secondary" disabled={view.image?.message === m.message_id && view.image.busy} onClick={() => void openImage(m)}>Открыть изображение</button></>}
            {view.image?.message === m.message_id && view.image.version === m.version && !view.image.source?.aborted && currentImageEligible(m) && <>
              {view.image.busy && <p role="status">Проверяем доступ к изображению…</p>}
              {view.image.error && <p role="alert">{view.image.error}</p>}
              {view.image.grant && <img key={view.image.grant.url} alt="Изображение из диалога" src={view.image.grant.url}
                crossOrigin="anonymous" referrerPolicy="no-referrer" onError={() => {
                  if (view.image && current() && imageState.current === view.image) {
                    update({ image: {...view.image, busy:false, grant:null, error:'Изображение не загрузилось. Запросите доступ снова.'} });
                  }
                }} />}
            </>}
          </div>}
          {activeSource?.target.messageId === m.message_id && <button type="button" className="secondary"
            onClick={() => activeSource.target.close(true)}>Вернуться к запросу</button>}
        </article></li>)}</ol>
        {view.messages.cursor && <button disabled={view.messages.busy || p?.phase === 'sending'} onClick={() => void history(view.selected, view.messages.cursor)}>Ещё сообщения</button>}
        {view.messages.items !== null && view.messages.cursor === null && !view.messages.busy && <p className="muted">Начало истории.</p>}
        <p className="muted">Изменения появляются после обновления сообщений. Уже выданная ссылка действует до истечения срока. «Канал принял» не означает получение или прочтение клиентом. UNKNOWN не отправляется повторно.</p>
        {view.selected && <form className="form reply-form" onSubmit={submit}><label htmlFor="manual-reply">Ручной текстовый ответ</label><textarea id="manual-reply" rows={4} value={matching && p && p.phase !== 'confirmed' ? p.body.text : view.draft} onChange={e => update({ draft: e.target.value })} disabled={!!p || controlPending || contextPending} aria-describedby="reply-help" /><p id="reply-help" className="muted">1–4096 символов Unicode. Пробелы и переносы сохраняются; Enter добавляет строку.</p><button type="submit" disabled={!!p || controlPending || contextPending || view.messages.busy}>Проверить и отправить</button></form>}
        {view.notice && <p role="status">{view.notice}</p>}
        {view.receipt && <p className="muted">Принятие намерения: {view.receipt.accepted_at}. Текущее состояние — в истории, даже если сообщение находится на другой странице.</p>}
        {matching && p && <div className="notice" aria-live="polite">
          {p.phase === 'sending' && <p>Принимаем намерение… Повторная отправка заблокирована.</p>}
          {p.phase === 'confirmed' && <><p>Намерение подтверждено. Повторяется только чтение.</p><button disabled={view.messages.busy} onClick={() => void history()}>Повторить чтение сообщений</button></>}
          {p.phase === 'uncertain' && <><p>Результат запроса неизвестен. Исходный ответ сохранён в памяти страницы.</p>{session === p.failedSession ? <button onClick={recover}>Проверить сессию для ответа</button> : <button disabled={view.messages.busy} onClick={() => void send(p)}>Повторить исходный ответ</button>}</>}
          {p.phase === 'conflict' && <p role="alert">Конфликтующее намерение требует ручного завершения.</p>}
          {p.phase !== 'sending' && p.phase !== 'confirmed' && <button className="secondary" onClick={discard}>Завершить ответ без повтора</button>}
        </div>}
      </section></div>
    </section>)}
  </>}
  </ConversationControl>}
  </HumanContextPanel>;
}
