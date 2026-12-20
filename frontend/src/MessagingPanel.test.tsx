import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ComponentProps } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { escalationApi, EscalationError } from './escalation-api';
import type { EscalationSource } from './EscalationsPanel';
import { api } from './api';
import { controlApi, ControlReceipt } from './conversation-control-api';
import { HumanContextError, HumanContextState, ReconcileReceipt, humanContextApi } from './human-context-api';
import { controlState, controlReceipt } from './messaging-fixtures.test-helper';
import { PortfolioError, portfolioApi } from './portfolio-api';
import { MessagingPanel } from './MessagingPanel';
import { billingApi, BillingError } from './billing-api';
import { billing } from './billing-fixtures.test-helper';
import { MessagingError, Message, ReadGrant, SendReceipt, messagingApi } from './messaging-api';
import { connection, conversation, conversationId, deferred, id, message, ok, outbound, page, photo, portfolioPhoto, receipt, session, when, ws } from './messaging-fixtures.test-helper';

beforeEach(() => {
  // Retained pre-native scenarios use the accepted legacy OFF_UNUSED projection.
  // No messaging entitlement or control permission is inferred from this state.
  vi.spyOn(humanContextApi,'read').mockImplementation(async c=>({...controlState(c),policy:'OFF_UNUSED',policy_epoch:'0',observation_epoch:'0',ingress_checkpoint:'0',input_state_hash:'a'.repeat(64),input_gap_limit_exceeded:false,has_unsequenced_context_input:false,current_revision:null,review_status:'POLICY_INACTIVE',context_blockers:['POLICY_INACTIVE'],resume_blockers:[],history_truncated:false,coverage_status:'UNCONFIRMED',pending_context_input:false,has_failed_context_input:false,unreviewed_failed_context_input:false,automation_work:{state:'IDLE',reason:null,job_id:null,turn_id:null,observed_at:controlState(c).observed_at}} satisfies HumanContextState));
  vi.spyOn(humanContextApi,'observations').mockResolvedValue({items:[],next_cursor:null,through_epoch:'0',current_epoch:'0',observed_at:when});
  vi.spyOn(humanContextApi,'reconcile');
  vi.spyOn(escalationApi,'list').mockResolvedValue({items:[],next_cursor:null,observed_at:'2030-01-01T00:00:00.000000Z'});
  vi.spyOn(controlApi,'read').mockImplementation(async context=>controlState(context));
  vi.spyOn(controlApi,'command').mockImplementation(async(context,operation,body)=>controlReceipt(operation,body,context));
  vi.spyOn(portfolioApi,'preview').mockResolvedValue(new Blob(['synthetic'],{type:'image/png'}));
  Object.defineProperty(URL,'createObjectURL',{configurable:true,writable:true,value:vi.fn(()=> 'blob:synthetic-owner-preview')});
  Object.defineProperty(URL,'revokeObjectURL',{configurable:true,writable:true,value:vi.fn()});
  vi.spyOn(messagingApi,'connections').mockResolvedValue(page(connection()));
  vi.spyOn(messagingApi,'conversations').mockResolvedValue(page(conversation()));
  vi.spyOn(messagingApi,'messages').mockResolvedValue(page(message()));
  vi.spyOn(messagingApi,'send').mockResolvedValue(receipt());
  vi.spyOn(messagingApi,'grant').mockResolvedValue({ url:'https://files.example/private?sig=opaque', expires_at:'2030-01-01T00:00:00.000000Z' });
});
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); });
function setup(portfolio?: ComponentProps<typeof MessagingPanel>['portfolio']) {
  const props={session:session(),workspace:ws,recover:vi.fn(),expired:vi.fn(),portfolio};
  return { ...render(<MessagingPanel {...props}/>), props };
}
const ready = () => waitFor(() => expect(screen.getByRole('button',{name:'Проверить и отправить'})).toBeEnabled());
async function submit(text='  Оригинал\ne\u0301🙂  ') {
  await ready(); fireEvent.change(screen.getByLabelText('Ручной текстовый ответ'),{target:{value:text}});
  await act(async()=>fireEvent.submit(screen.getByRole('button',{name:'Проверить и отправить'}).closest('form')!));
}
const newSession = (v: ReturnType<typeof setup>, token='recovered') => v.rerender(<MessagingPanel {...v.props} session={session(token)}/>);

describe('navigation from an owner request to its source', () => {
  const sourceConversation = conversation();
  const other = conversation(25);
  const caption = 'Можно перекрыть её розой?';
  const original = {...photo('READY', 35), current:{...photo().current, text:caption}};
  const otherMessage = {...message(36, 'Диалог другого клиента'), conversation_id:other.conversation_id};
  const otherButton = () => screen.getByTestId(`conversation-${other.conversation_id}`);

  function mountSource() {
    const request = new AbortController();
    const target = {
      actor:session().user_account_id,
      business:sourceConversation.business_id,
      context:{workspace:ws, conversation:conversationId, client:sourceConversation.client_id, escalation:id(26)},
      messageId:original.message_id,
      signal:request.signal,
      verify:vi.fn<EscalationSource['verify']>().mockResolvedValue(true),
      finish:vi.fn<EscalationSource['finish']>(),
      close:vi.fn<EscalationSource['close']>(() => request.abort()),
    } satisfies EscalationSource;
    vi.mocked(messagingApi.conversations).mockResolvedValue(page(other, sourceConversation));
    vi.mocked(messagingApi.messages).mockImplementation(async (_, id) => id === other.conversation_id
      ? page(otherMessage) : page(photo(), original));
    const props = {session:session(), workspace:ws, business:sourceConversation.business_id, recover:vi.fn(), expired:vi.fn()};
    const view = render(<MessagingPanel {...props}/>);
    return {target, navigate: () => view.rerender(<MessagingPanel {...props} escalationSource={target}/>),
      changeScope: (patch: Partial<typeof props>) => view.rerender(<MessagingPanel {...props} {...patch} escalationSource={target}/>)};
  }
  it('focuses the exact photo through pagination and keeps a separate draft for each client', async () => {
    const resolve = vi.spyOn(escalationApi, 'command');
    const {target, navigate} = mountSource();
    await screen.findByText(otherMessage.text!);
    vi.mocked(messagingApi.conversations).mockResolvedValueOnce({items:[other],next_cursor:'target-dialog'})
      .mockResolvedValueOnce(page(sourceConversation));
    vi.mocked(messagingApi.messages).mockResolvedValueOnce({items:[photo()],next_cursor:'target-message'})
      .mockResolvedValueOnce(page(original));
    const draft = screen.getByLabelText('Ручной текстовый ответ');
    fireEvent.change(draft, {target:{value:'Ответ другому клиенту'}});
    navigate();
    const row = await screen.findByTestId(`message-${original.message_id}`);
    expect(row).toHaveFocus();
    expect(row).toHaveTextContent(caption);
    expect(draft).toHaveValue('');
    expect(messagingApi.grant).not.toHaveBeenCalled();
    fireEvent.click(within(row).getByRole('button', {name:'Открыть изображение'}));
    expect(await within(row).findByRole('img')).toBeVisible();
    expect(messagingApi.grant).toHaveBeenCalledExactlyOnceWith(ws, conversationId, original.message_id,
      original.file!.file_id, session().csrf_token, expect.any(AbortSignal));
    fireEvent.click(within(row).getByRole('button', {name:'Вернуться к запросу'}));
    expect(target.close).toHaveBeenCalledWith(true);
    await waitFor(() => expect(within(row).queryByRole('img')).toBeNull());
    await act(async () => fireEvent.click(otherButton()));
    expect(draft).toHaveValue('Ответ другому клиенту');
    expect(messagingApi.send).not.toHaveBeenCalled();
    expect(controlApi.command).not.toHaveBeenCalled();
    expect(resolve).not.toHaveBeenCalled();
  });
  it.each(['client', 'business'] as const)('rejects a mismatch in the linked %s before reading the history', async mismatch => {
    const {target, navigate} = mountSource();
    await screen.findByText(otherMessage.text!);
    const foreign = {...sourceConversation, [mismatch === 'client' ? 'client_id' : 'business_id']:id(80)};
    vi.mocked(messagingApi.conversations).mockResolvedValueOnce(page(other, foreign));
    navigate();
    await waitFor(() => expect(target.finish).toHaveBeenCalledWith(expect.stringContaining('недоступно')));
    expect(messagingApi.messages).toHaveBeenCalledTimes(1);
    expect(otherButton()).toHaveAttribute('aria-pressed', 'true');
    expect(messagingApi.grant).not.toHaveBeenCalled();
  });
  it('keeps the existing selection when the exact original photo is unavailable', async () => {
    const {target, navigate} = mountSource();
    await screen.findByText(otherMessage.text!);
    vi.mocked(messagingApi.messages).mockResolvedValueOnce(page(photo(), photo('FAILED', 35)));
    navigate();
    await waitFor(() => expect(target.finish).toHaveBeenCalledWith(expect.stringContaining('изображение недоступно')));
    expect(otherButton()).toHaveAttribute('aria-pressed', 'true');
    expect(messagingApi.grant).not.toHaveBeenCalled();
  });
  it('revalidates the source before opening the photo and skips a grant for an outdated source', async () => {
    const {target, navigate} = mountSource();
    await screen.findByText(otherMessage.text!);
    navigate();
    const row = await screen.findByTestId(`message-${original.message_id}`);
    target.verify.mockResolvedValueOnce(false);
    fireEvent.click(within(row).getByRole('button', {name:'Открыть изображение'}));
    expect(await within(row).findByRole('alert')).toHaveTextContent('Исходное сообщение изменилось');
    expect(messagingApi.grant).not.toHaveBeenCalled();
  });
  it.each(['dialog', 'request', 'business', 'actor'] as const)('drops late source history after a change of %s', async change => {
    const {target, navigate, changeScope} = mountSource();
    await screen.findByText(otherMessage.text!);
    const late = deferred<ReturnType<typeof page<Message>>>();
    const history = vi.mocked(messagingApi.messages).mockReturnValueOnce(late.promise);
    navigate();
    await waitFor(() => expect(history).toHaveBeenLastCalledWith(ws, conversationId, null, expect.any(AbortSignal)));
    const signal = history.mock.calls.at(-1)![3];
    if (change === 'dialog') fireEvent.click(otherButton());
    if (change === 'request') act(() => target.close());
    if (change === 'business') changeScope({business:id(81)});
    if (change === 'actor') changeScope({session:{...session(),user_account_id:id(82)}});
    await act(async () => late.resolve(page(original)));
    expect(signal?.aborted).toBe(true);
    expect(target.verify).not.toHaveBeenCalled();
    expect(screen.queryByTestId(`message-${original.message_id}`)).toBeNull();
    expect(messagingApi.grant).not.toHaveBeenCalled();
  });
  it('drops a late image grant when the originating request is closed', async () => {
    const {target, navigate} = mountSource();
    await screen.findByText(otherMessage.text!);
    navigate();
    const row = await screen.findByTestId(`message-${original.message_id}`);
    const late = deferred<ReadGrant>();
    const grant = vi.mocked(messagingApi.grant).mockReturnValueOnce(late.promise);
    fireEvent.click(within(row).getByRole('button', {name:'Открыть изображение'}));
    await waitFor(() => expect(grant).toHaveBeenCalledTimes(1));
    const signal = grant.mock.calls[0][5];
    fireEvent.click(within(row).getByRole('button', {name:'Вернуться к запросу'}));
    await act(async () => late.resolve({url:'https://files.example/private', expires_at:when}));
    expect(signal?.aborted).toBe(true);
    expect(within(row).queryByRole('img')).toBeNull();
  });
});

describe('manual/control intent coordination',()=>{
  it('accepted native save and failed current GET stay in read-only recovery without self-refreshing or CONTROL/send POST',async()=>{
    const legacy=vi.mocked(humanContextApi.read).getMockImplementation()!,c={workspace:ws,conversation:conversationId,client:conversation().client_id};const off=await legacy(c);const on:HumanContextState={...off,policy:'ON',policy_epoch:'1',review_status:'BOOTSTRAP_REQUIRED',context_blockers:['CONTEXT_CONFIRMATION_REQUIRED'],resume_blockers:['CONTEXT_CONFIRMATION_REQUIRED']};vi.mocked(humanContextApi.read).mockResolvedValueOnce(on).mockRejectedValueOnce(new TypeError('read lost')).mockResolvedValue(on);
    vi.mocked(humanContextApi.reconcile).mockImplementation(async(c,b)=>({outcome:'ACCEPTED',result:{workspace_id:c.workspace,conversation_id:c.conversation,client_id:c.client,receipt_id:id(81),revision_id:id(81),revision_no:'1',previous_revision_id:null,audit_event_id:id(82),control_generation:b.expected_control_generation,previous_context_version:b.expected_context_version,accepted_context_version:String(BigInt(b.expected_context_version)+1n),policy_epoch:b.expected_policy_epoch,observation_epoch:b.expected_observation_epoch,reviewed_ingress_checkpoint:b.expected_ingress_checkpoint,reviewed_input_state_hash:b.expected_input_state_hash,disposition:b.disposition,source_media:b.source_media,coverage:'OWNER_ASSERTED_TEXT_ONLY',accepted_at:when}}));
    setup();await screen.findByLabelText('Новый полный контекст');await waitFor(()=>expect(screen.getByRole('button',{name:'Обновить наблюдения'})).toBeEnabled());fireEvent.change(screen.getByLabelText('Новый полный контекст'),{target:{value:'Explicit context'}});fireEvent.click(screen.getByLabelText('Подтверждаю полную замену или отзыв прежнего контекста'));fireEvent.click(screen.getByLabelText('Я сверил доступный контекст и существенные договорённости'));fireEvent.click(screen.getByRole('button',{name:'Сохранить сверенный контекст'}));await screen.findByText('Сохранение подтверждено. Повторяется только чтение.');expect(humanContextApi.read).toHaveBeenCalledTimes(2);expect(humanContextApi.reconcile).toHaveBeenCalledTimes(1);expect(controlApi.command).not.toHaveBeenCalled();expect(messagingApi.send).not.toHaveBeenCalled();
  });
  it('blocks manual and CONTROL while a native reconciliation is unresolved, using synchronous shared refs',async()=>{
    const legacy=vi.mocked(humanContextApi.read).getMockImplementation()!;vi.mocked(humanContextApi.read).mockImplementation(async(c,signal)=>({...await legacy(c,signal),policy:'ON',policy_epoch:'1',review_status:'BOOTSTRAP_REQUIRED',context_blockers:['CONTEXT_CONFIRMATION_REQUIRED'],resume_blockers:['CONTEXT_CONFIRMATION_REQUIRED']}));
    const pending=deferred<ReconcileReceipt>();vi.mocked(humanContextApi.reconcile).mockReturnValueOnce(pending.promise);setup();await ready();await screen.findByLabelText('Новый полный контекст');await waitFor(()=>expect(screen.getByRole('button',{name:'Обновить наблюдения'})).toBeEnabled());fireEvent.change(screen.getByLabelText('Новый полный контекст'),{target:{value:'Complete replacement'}});fireEvent.click(screen.getByLabelText('Подтверждаю полную замену или отзыв прежнего контекста'));fireEvent.click(screen.getByLabelText('Я сверил доступный контекст и существенные договорённости'));fireEvent.click(screen.getByRole('button',{name:'Сохранить сверенный контекст'}));
    fireEvent.submit(screen.getByRole('button',{name:'Проверить и отправить'}).closest('form')!);fireEvent.click(screen.getByRole('button',{name:'Забрать управление'}));expect(messagingApi.send).not.toHaveBeenCalled();expect(controlApi.command).not.toHaveBeenCalled();expect(humanContextApi.reconcile).toHaveBeenCalledTimes(1);expect(screen.getByLabelText('Ручной текстовый ответ')).toBeDisabled();expect(screen.getByRole('button',{name:'Забрать управление'})).toBeDisabled();await act(async()=>pending.reject(new TypeError('lost')));expect(screen.getByRole('button',{name:'Проверить и отправить'})).toBeDisabled();
  });
  it('blocks manual submit synchronously while CONTROL is unresolved',async()=>{
    const pending=deferred<ControlReceipt>();vi.mocked(controlApi.command).mockReturnValue(pending.promise);setup();await ready();
    fireEvent.change(screen.getByLabelText('Ручной текстовый ответ'),{target:{value:'Draft'}});
    await waitFor(()=>expect(screen.getByRole('button',{name:'Разрешить автоматику'})).toBeEnabled());
    fireEvent.click(screen.getByRole('button',{name:'Разрешить автоматику'}));
    fireEvent.submit(screen.getByRole('button',{name:'Проверить и отправить'}).closest('form')!);
    expect(messagingApi.send).not.toHaveBeenCalled();expect(screen.getByLabelText('Ручной текстовый ответ')).toBeDisabled();
    await act(async()=>pending.resolve(controlReceipt()));await ready();expect(screen.getByLabelText('Ручной текстовый ответ')).toHaveValue('Draft');
  });
  it('blocks CONTROL during manual recovery and reads HUMAN after valid202 without control POST',async()=>{
    const pending=deferred<SendReceipt>();vi.mocked(messagingApi.send).mockReturnValue(pending.promise);
    vi.mocked(controlApi.read).mockResolvedValueOnce({...controlState(),control_mode:'AI'}).mockResolvedValue(controlState());setup();await screen.findByText('Автоматика разрешена');await submit();
    expect(screen.getByRole('button',{name:'Забрать управление'})).toBeDisabled();fireEvent.click(screen.getByRole('button',{name:'Забрать управление'}));expect(controlApi.command).not.toHaveBeenCalled();
    await act(async()=>pending.resolve(receipt()));await screen.findByText('Управление у мастера');await ready();expect(controlApi.read).toHaveBeenCalledTimes(2);expect(controlApi.command).not.toHaveBeenCalled();
  });
});

describe('owner conversation view and private reads', () => {
  it('follows each history cursor until the reply is loaded and reuses the row on repeat', async()=>{
    const reply=message(41,'Отклоняю Q-123');
    const read=vi.mocked(messagingApi.messages)
      .mockResolvedValueOnce({items:[message()],next_cursor:'first'})
      .mockResolvedValueOnce({items:[message(40)],next_cursor:'second'})
      .mockResolvedValueOnce({items:[reply],next_cursor:'third'});
    setup((context,_,_refresh,openMessage)=>context&&<button onClick={()=>openMessage(reply.message_id,new AbortController().signal)}>Ответ клиента</button>);
    const link=await screen.findByRole('button',{name:'Ответ клиента'});
    await userEvent.click(link);
    const row=await screen.findByTestId(`message-${reply.message_id}`);
    expect(row).toHaveFocus();
    expect(row.querySelector('.message-text')?.textContent).toBe(reply.text);
    expect(read.mock.calls.map(([,conversation,cursor])=>[conversation,cursor])).toEqual([
      [conversationId,null],[conversationId,'first'],[conversationId,'second'],
    ]);
    await userEvent.click(link);
    expect(row).toHaveFocus();
    expect(read).toHaveBeenCalledTimes(3);
  });

  it.each(['work','conversation'])('ignores an old reply returned after switching %s',async change=>{
    const other=conversation(25), navigation=new AbortController();
    const late=deferred<ReturnType<typeof page<Message>>>();
    vi.mocked(messagingApi.conversations).mockResolvedValue(page(conversation(),other));
    const read=vi.mocked(messagingApi.messages)
      .mockResolvedValueOnce({items:[message()],next_cursor:'older'})
      .mockReturnValueOnce(late.promise)
      .mockResolvedValueOnce(page({...message(43),conversation_id:other.conversation_id}));
    const reply=message(42,'Отклоняю Q-123');
    setup((context,_,_refresh,openMessage)=>context?.conversation_id===conversationId&&<>
      <button onClick={()=>openMessage(reply.message_id,navigation.signal)}>Ответ клиента</button>
      <button onClick={()=>navigation.abort()}>Выбрать другую заявку</button>
    </>);
    await userEvent.click(await screen.findByRole('button',{name:'Ответ клиента'}));
    expect(read).toHaveBeenLastCalledWith(ws,conversationId,'older',expect.any(AbortSignal));
    const control=change==='work'
      ?screen.getByRole('button',{name:'Выбрать другую заявку'})
      :screen.getByTestId(`conversation-${other.conversation_id}`);
    await userEvent.click(control);
    if(change==='work')expect(read.mock.calls[1][3]?.aborted).toBe(true);
    await act(async()=>late.resolve(page(reply)));
    expect(screen.queryByTestId(`message-${reply.message_id}`)).not.toBeInTheDocument();
    expect(control).toHaveFocus();
    expect(screen.getByRole('button',{name:'Обновить сообщения'})).toBeEnabled();
  });

  it('uses OWNER role with frozen permissions and shows safe exact text', async()=>{
    const v=setup(); await ready();
    expect(screen.getByText('CONTROLLED · LOCAL/TEST · Доступно по наблюдению')).toBeVisible();
    const text=screen.getByTestId(`message-${id(6)}`).querySelector('.message-text'); expect(text?.textContent).toBe(message().text); expect(text?.querySelector('script')).toBeNull();
    for(const role of ['ADMIN','PROVIDER'] as const) { v.rerender(<MessagingPanel {...v.props} session={{...session(),memberships:[{...session().memberships[0],role}]}}/>); expect(screen.queryByRole('region',{name:'Переписка'})).toBeNull(); }
  });
  it('renders all connection/file/delivery states without gating on observations or billing', async()=>{
    vi.mocked(messagingApi.connections).mockResolvedValue(page(...(['AVAILABLE','DISABLED','RIGHTS_MISSING','UNVERIFIED','UNAVAILABLE'] as const).map((state,i)=>({...connection(20+i),provider:'TELEGRAM' as const,state}))));
    vi.mocked(messagingApi.messages).mockResolvedValue(page(...(['PENDING','DISPATCHING','SENT','FAILED','UNKNOWN'] as const).map((state,i)=>({...outbound(state),message_id:id(30+i)})), photo('PENDING',50), photo('FAILED',51),photo()));
    setup(); await ready();
    for(const text of ['Доступно по наблюдению','Подключение отключено','Недостаточно прав','Требует проверки','Последняя проверка не удалась','В очереди','Отправка начата','Канал принял','Отправка отклонена','Результат неизвестен — повтора нет']) expect(screen.getAllByText(new RegExp(text)).length).toBeGreaterThan(0);
    expect(screen.getByText('Изображение загружается.')).toBeVisible(); expect(screen.getByText(/Изображение недоступно · INVALID_INPUT/)).toBeVisible();
    expect(screen.getByRole('button',{name:'Открыть изображение'})).toBeEnabled(); expect(screen.queryByRole('button',{name:/resend|отправить повторно/i})).toBeNull();
  });
  it('keeps mixed manual and automated history neutral with every delivery status', async()=>{
    const states=['PENDING','DISPATCHING','SENT','FAILED','UNKNOWN'] as const;
    const rows=states.flatMap((state,i)=>[
      {...outbound(state),message_id:id(130+i),text:`Manual ${state}`,current:{...outbound(state).current,text:`Manual ${state}`}},
      {...outbound(state),message_id:id(140+i),text:`CONTROLLED GUARDS TEST ${state}`,current:{...outbound(state).current,text:`CONTROLLED GUARDS TEST ${state}`}},
    ]);
    vi.mocked(messagingApi.messages).mockResolvedValue(page(message(),...rows));
    setup(); await ready();
    expect(screen.getAllByText('Исходящее')).toHaveLength(10);
    expect(screen.queryByText('Ручной ответ')).toBeNull();
    for(const row of rows) expect(screen.getByTestId(`message-${row.message_id}`)).toHaveTextContent(row.text!);
    expect(screen.getByLabelText('Ручной текстовый ответ')).toBeEnabled();
    expect(messagingApi.send).not.toHaveBeenCalled();
  });
  it('uses opaque pagination, replaces current projections, resets pages on refresh', async()=>{
    vi.mocked(messagingApi.connections).mockResolvedValueOnce({items:[connection()],next_cursor:'connection_cursor'}).mockResolvedValue(page({...connection(),state:'DISABLED'}));
    vi.mocked(messagingApi.conversations).mockResolvedValueOnce({items:[conversation()],next_cursor:'conversation_cursor'}).mockResolvedValue(page(conversation(10)));
    vi.mocked(messagingApi.messages).mockResolvedValueOnce({items:[outbound()],next_cursor:'message_cursor'}).mockResolvedValueOnce(page(outbound('SENT'),message(15))).mockResolvedValue(page(message(16)));
    setup(); await ready();
    fireEvent.click(screen.getByRole('button',{name:'Ещё подключения'})); fireEvent.click(screen.getByRole('button',{name:'Ещё диалоги'})); fireEvent.click(screen.getByRole('button',{name:'Ещё сообщения'}));
    await screen.findByText('Канал принял'); expect(screen.getAllByTestId(`message-${id(6)}`)).toHaveLength(1);
    expect(messagingApi.messages).toHaveBeenLastCalledWith(ws,conversationId,'message_cursor',expect.any(AbortSignal));
    expect(messagingApi.connections).toHaveBeenLastCalledWith(ws,'connection_cursor',expect.any(AbortSignal)); expect(messagingApi.conversations).toHaveBeenLastCalledWith(ws,'conversation_cursor',expect.any(AbortSignal));
    fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'})); await screen.findByTestId(`message-${id(16)}`);
    expect(screen.queryByTestId(`message-${id(6)}`)).toBeNull(); expect(screen.queryByRole('button',{name:'Ещё сообщения'})).toBeNull(); expect(messagingApi.send).not.toHaveBeenCalled();
  });
  it.each(['success','401','403'])('ignores late %s across actor/Workspace/session changes before auth handling', async kind=>{
    const old=deferred<ReturnType<typeof page<Message>>>(); vi.mocked(messagingApi.messages).mockImplementationOnce(()=>old.promise).mockResolvedValue(page(message(90,'Current context')));
    const v=setup(); await waitFor(()=>expect(messagingApi.messages).toHaveBeenCalledTimes(1));
    const next={...session('other'),user_account_id:id(80),memberships:[{...session().memberships[0],workspace_id:id(81)}]};
    v.rerender(<MessagingPanel {...v.props} session={next} workspace={id(81)}/>); await screen.findByText('Current context');
    await act(async()=>{ if(kind==='success')old.resolve(page(message(6,'Old private text')));else old.reject(new MessagingError(Number(kind),kind==='401'?'SESSION_REQUIRED':'ACCESS_DENIED')); });
    expect(screen.queryByText('Old private text')).toBeNull(); expect(screen.getByText('Current context')).toBeVisible(); expect(v.props.expired).not.toHaveBeenCalled(); expect(v.props.recover).not.toHaveBeenCalled();
  });
  it('ignores an old conversation read even after switching back to the same ID', async()=>{
    const old=deferred<ReturnType<typeof page<Message>>>(); vi.mocked(messagingApi.conversations).mockResolvedValue(page(conversation(),conversation(10)));
    vi.mocked(messagingApi.messages).mockImplementationOnce(()=>old.promise).mockResolvedValue(page(message(90,'Fresh projection'))); setup();
    fireEvent.click(await screen.findByTestId(`conversation-${id(10)}`)); await screen.findByText('Fresh projection'); fireEvent.click(screen.getByTestId(`conversation-${conversationId}`)); await ready();
    await act(async()=>old.reject(new MessagingError(403,'ACCESS_DENIED'))); expect(screen.getByText('Fresh projection')).toBeVisible(); expect(screen.queryByText('Нет доступа к переписке')).toBeNull();
  });
  it('closes the conversation opened from a reminder and ignores a late history read', async () => {
    const target = {conversation: id(95), client: id(96), reason: 'Окно ответа в Telegram закрыто.'};
    vi.mocked(messagingApi.messages)
      .mockResolvedValueOnce(page(message()))
      .mockResolvedValueOnce(page({...message(97, 'Подтверждение клиента А'), conversation_id: target.conversation}));
    const view = setup();
    await ready();
    view.rerender(<MessagingPanel {...view.props} reminderTarget={target}/>);
    await screen.findByText('Подтверждение клиента А');
    const history = screen.getByRole('region', {name: 'История сообщений'});
    expect(history).toHaveTextContent(target.reason);
    expect(history).toHaveAttribute('id', `conversation-${target.conversation}`);

    const pending = deferred<ReturnType<typeof page<Message>>>();
    vi.mocked(messagingApi.messages).mockReturnValueOnce(pending.promise);
    fireEvent.click(screen.getByRole('button', {name: 'Обновить сообщения'}));
    view.rerender(<MessagingPanel {...view.props} reminderTarget={null}/>);
    expect(history).not.toHaveAttribute('id');
    expect(history).not.toHaveTextContent(target.reason);
    expect(window.location.hash).toBe('');
    await act(async () => pending.resolve(page({...message(98, 'Поздняя история'), conversation_id: target.conversation})));
    expect(screen.queryByText('Поздняя история')).not.toBeInTheDocument();
    expect(messagingApi.send).not.toHaveBeenCalled();
  });
  it('clears all protected views on current denial; history was never gated by subscription', async()=>{
    const v=setup(); await ready(); vi.mocked(messagingApi.messages).mockRejectedValue(new MessagingError(403,'ACCESS_DENIED')); fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'}));
    await screen.findByText('Нет доступа к переписке'); expect(screen.queryByLabelText('Ручной текстовый ответ')).toBeNull(); expect(screen.queryByTestId(`message-${id(6)}`)).toBeNull(); fireEvent.click(screen.getByRole('button',{name:'Проверить доступ к переписке'})); expect(v.props.recover).toHaveBeenCalledTimes(1);
  });
  it('opens only an explicit grant, drops URL on expiry/error/context; never re-signs automatically', async()=>{
    vi.mocked(messagingApi.messages).mockResolvedValue(page(photo())); const v=setup(); await ready(); expect(messagingApi.grant).not.toHaveBeenCalled();
    const url='https://files.example/path%2Fphoto?sig=unchanged'; vi.mocked(messagingApi.grant).mockResolvedValue({url,expires_at:new Date(Date.now()+5000).toISOString().replace('Z','000Z')});
    vi.useFakeTimers(); await act(async()=>fireEvent.click(screen.getByRole('button',{name:'Открыть изображение'})));
    expect(screen.getByRole('img')).toHaveAttribute('src',url); expect(screen.getByRole('img')).toHaveAttribute('referrerpolicy','no-referrer'); expect(screen.getByRole('img')).toHaveAttribute('crossorigin','anonymous');
    await act(async()=>vi.advanceTimersByTime(5001)); expect(screen.queryByRole('img')).toBeNull(); expect(messagingApi.grant).toHaveBeenCalledTimes(1); vi.useRealTimers();
    vi.mocked(messagingApi.grant).mockResolvedValue({url,expires_at:'2030-01-01T00:00:00.000000Z'}); fireEvent.click(screen.getByRole('button',{name:'Открыть изображение'})); fireEvent.error(await screen.findByRole('img')); expect(screen.queryByRole('img')).toBeNull(); expect(messagingApi.grant).toHaveBeenCalledTimes(2);
    fireEvent.click(screen.getByRole('button',{name:'Открыть изображение'})); await screen.findByRole('img'); v.rerender(<MessagingPanel {...v.props} session={null} workspace=""/>); expect(screen.queryByRole('img')).toBeNull(); expect(localStorage.length+sessionStorage.length).toBe(0);
  });
  it.each(['grant','401'])('late private %s cannot reopen data or expire a new session', async kind=>{
    vi.mocked(messagingApi.messages).mockResolvedValue(page(photo())); const old=deferred<ReadGrant>(); vi.mocked(messagingApi.grant).mockImplementation(()=>old.promise); const v=setup(); await ready(); fireEvent.click(screen.getByRole('button',{name:'Открыть изображение'})); newSession(v); await ready();
    await act(async()=>{if(kind==='grant')old.resolve({url:'https://files.example/old?sig=private',expires_at:'2030-01-01T00:00:00.000000Z'});else old.reject(new MessagingError(401,'SESSION_REQUIRED'));}); expect(screen.queryByRole('img')).toBeNull(); expect(v.props.expired).not.toHaveBeenCalled();
  });
});
describe('one frozen intention and receipt-aware recovery',()=>{
  it('blocks pagination during POST and reads a fresh first page after202 without another send',async()=>{
    const accepted=deferred<SendReceipt>();
    const fresh=deferred<ReturnType<typeof page<Message>>>();
    vi.mocked(messagingApi.send).mockImplementationOnce(()=>accepted.promise);
    vi.mocked(messagingApi.messages).mockResolvedValueOnce({items:[message()],next_cursor:'older_cursor'}).mockImplementationOnce(()=>fresh.promise);
    setup(); await submit('Exact pending reply');
    const more=screen.getByRole('button',{name:'Ещё сообщения'});
    expect(more).toBeDisabled(); fireEvent.click(more);
    expect(messagingApi.messages).toHaveBeenCalledTimes(1);
    await act(async()=>accepted.resolve(receipt()));
    expect(messagingApi.messages).toHaveBeenCalledTimes(2);
    expect(messagingApi.messages).toHaveBeenLastCalledWith(ws,conversationId,null,expect.any(AbortSignal));
    expect(screen.getByRole('button',{name:'Проверить и отправить'})).toBeDisabled();
    await act(async()=>fresh.resolve(page({...outbound(),message_id:receipt().message_id,text:'Exact pending reply',current:{...outbound().current,text:'Exact pending reply'}})));
    await ready(); expect(screen.getByTestId(`message-${receipt().message_id}`)).toHaveTextContent('В очереди');
    expect(screen.getByLabelText('Ручной текстовый ответ')).toHaveValue(''); expect(messagingApi.send).toHaveBeenCalledTimes(1);
  });
  it('blocks double submit, freezes exact astral text and uses202 only as intention',async()=>{
    const pending=deferred<SendReceipt>(); vi.mocked(messagingApi.send).mockImplementation(()=>pending.promise); setup(); const text=' 🙂'.repeat(2000)+'\ne\u0301 ';
    await submit(text); const form=screen.getByRole('button',{name:'Проверить и отправить'}).closest('form')!; fireEvent.submit(form);fireEvent.submit(form); expect(messagingApi.send).toHaveBeenCalledTimes(1); expect(vi.mocked(messagingApi.send).mock.calls[0][2].text).toBe(text); expect(Object.isFrozen(vi.mocked(messagingApi.send).mock.calls[0][2])).toBe(true);
    await act(async()=>pending.resolve(receipt())); await ready(); expect(screen.getByText(/Намерение принято. Доставка/)).toBeVisible(); expect(screen.queryByText('Канал принял',{exact:true})).toBeNull(); expect(screen.getByLabelText('Ручной текстовый ответ')).toHaveValue('');
  });
  it('valid202 then failed GET recovers only through reads, including auth recovery',async()=>{
    const v=setup(); await ready(); vi.mocked(messagingApi.messages).mockRejectedValueOnce(new MessagingError(503,'UNAVAILABLE')).mockResolvedValue(page(outbound('UNKNOWN'))); await submit();
    await screen.findByText('Намерение подтверждено. Повторяется только чтение.'); expect(screen.queryByRole('button',{name:'Повторить исходный ответ'})).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:'Повторить чтение сообщений'})); await ready(); expect(screen.getByText(/Результат неизвестен — повтора нет/)).toBeVisible(); newSession(v); await ready(); expect(messagingApi.send).toHaveBeenCalledTimes(1);
  });
  it('retains original actor/Workspace/conversation/body/key across loss, CSRF and login recovery',async()=>{
    vi.mocked(messagingApi.send).mockRejectedValueOnce(new TypeError('lost response')).mockRejectedValueOnce(new MessagingError(403,'CSRF_REJECTED')).mockResolvedValue({...receipt(),outcome:'REPLAY'}); const v=setup(); await submit();
    await screen.findByText(/Результат запроса неизвестен/); fireEvent.click(screen.getByRole('button',{name:'Проверить сессию для ответа'})); expect(v.props.recover).toHaveBeenCalledTimes(1);
    v.rerender(<MessagingPanel {...v.props} session={null} workspace=""/>); expect(screen.queryByDisplayValue('  Оригинал\ne\u0301🙂  ')).toBeNull(); newSession(v,'fresh'); await waitFor(()=>expect(screen.getByRole('button',{name:'Повторить исходный ответ'})).toBeEnabled()); fireEvent.click(screen.getByRole('button',{name:'Повторить исходный ответ'}));
    await waitFor(()=>expect(v.props.recover).toHaveBeenCalledTimes(2)); newSession(v,'freshest'); await waitFor(()=>expect(screen.getByRole('button',{name:'Повторить исходный ответ'})).toBeEnabled()); fireEvent.click(screen.getByRole('button',{name:'Повторить исходный ответ'})); await ready();
    const calls=vi.mocked(messagingApi.send).mock.calls; expect(calls).toHaveLength(3); for(const c of calls) expect(c.slice(0,4)).toEqual(calls[0].slice(0,4)); expect(calls.map(c=>c[4])).toEqual(['csrf','fresh','freshest']);
  });
  it.each([409,422,429])('a first definitive%s keeps editable draft; after ambiguity it cannot imply rollback',async status=>{
    const error=new MessagingError(status,status===409?'NOT_ALLOWED':status===422?'INVALID_REQUEST':'RATE_LIMITED'); vi.mocked(messagingApi.send).mockRejectedValueOnce(error).mockRejectedValueOnce(new TypeError('lost')).mockRejectedValue(error);
    const v=setup(); await submit('  original  '); await ready(); expect(screen.getByLabelText('Ручной текстовый ответ')).toHaveValue('  original  ');
    await submit('  original  '); await screen.findByText(/Результат запроса неизвестен/); newSession(v); await waitFor(()=>expect(screen.getByRole('button',{name:'Повторить исходный ответ'})).toBeEnabled()); fireEvent.click(screen.getByRole('button',{name:'Повторить исходный ответ'}));
    await screen.findByText(/результат прежней попытки/); expect(screen.getByLabelText('Ручной текстовый ответ')).toBeDisabled(); expect(vi.mocked(messagingApi.send).mock.calls[2].slice(0,4)).toEqual(vi.mocked(messagingApi.send).mock.calls[1].slice(0,4));
  });
  it('stops key conflict and distinguishes structural503 without unlocking a new send',async()=>{
    vi.mocked(messagingApi.send).mockRejectedValueOnce(new MessagingError(503,'BILLING_STATE_UNAVAILABLE','BILLING_STATE_INVALID')).mockRejectedValueOnce(new MessagingError(409,'IDEMPOTENCY_KEY_CONFLICT')); const v=setup(); await submit();
    await screen.findByText(/BILLING_STATE_INVALID/); newSession(v); await waitFor(()=>expect(screen.getByRole('button',{name:'Повторить исходный ответ'})).toBeEnabled()); fireEvent.click(screen.getByRole('button',{name:'Повторить исходный ответ'})); await screen.findByText(/Конфликт ключа/); expect(screen.queryByRole('button',{name:'Повторить исходный ответ'})).toBeNull(); fireEvent.click(screen.getByRole('button',{name:'Завершить ответ без повтора'})); await ready(); expect(messagingApi.send).toHaveBeenCalledTimes(2);
  });
  it.each(['success','401'])('late POST%s cannot alter new conversation or new session',async kind=>{
    const old=deferred<SendReceipt>(); vi.mocked(messagingApi.send).mockImplementation(()=>old.promise); vi.mocked(messagingApi.conversations).mockResolvedValue(page(conversation(),conversation(10))); const v=setup(); await submit('Private frozen answer'); fireEvent.click(screen.getByTestId(`conversation-${id(10)}`)); await screen.findByText(/В прежнем контексте/);
    expect(screen.queryByDisplayValue('Private frozen answer')).toBeNull(); await act(async()=>{if(kind==='success')old.resolve(receipt());else old.reject(new MessagingError(401,'SESSION_REQUIRED'));}); expect(v.props.expired).not.toHaveBeenCalled(); expect(screen.queryByText(/Принятие намерения:/)).toBeNull(); expect(messagingApi.send).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button',{name:'Завершить ответ без повтора'})); await ready(); expect(messagingApi.send).toHaveBeenCalledTimes(1);
  });
  it('keyboard Enter remains newline and no UTF16 maxLength blocks valid scalars',async()=>{
    setup(); await ready(); const input=screen.getByLabelText('Ручной текстовый ответ'); expect(input).not.toHaveAttribute('maxlength'); const user=userEvent.setup(); await user.click(input); await user.type(input,'hello{Enter}world'); expect(input).toHaveValue('hello\nworld'); expect(messagingApi.send).not.toHaveBeenCalled(); await user.tab(); expect(screen.getByRole('button',{name:'Проверить и отправить'})).toHaveFocus();
  });
  it('full Console retains intent through401/login/focus, hard reload reads only; Ops stays separate',async()=>{
    vi.spyOn(billingApi,'read').mockRejectedValue(new TypeError('billing independent')); vi.spyOn(billingApi,'audit').mockResolvedValue({items:[],next_cursor:null}); let authenticated=true, checks=0;
    vi.stubGlobal('fetch',vi.fn((url:string)=>{if(url.endsWith('/auth/session')){checks++;return Promise.resolve(ok(authenticated?session(`csrf-${checks}`):{error:{code:'SESSION_REQUIRED'}},authenticated?200:401));}if(url.endsWith('/auth/bootstrap'))return Promise.resolve(ok({csrf_token:'challenge',expires_at:'2030-01-01T00:00:00Z'}));if(url.endsWith('/auth/login')){authenticated=true;return Promise.resolve(ok(session('logged-in')));}if(url.endsWith('/businesses'))return Promise.resolve(ok({businesses:[]}));return Promise.resolve(ok({status:'ok',component:'database'}));}));
    vi.mocked(messagingApi.send).mockRejectedValueOnce(new MessagingError(401,'SESSION_REQUIRED')).mockResolvedValue(receipt()); const v=render(<App/>); await ready(); authenticated=false; await submit('exact retained answer'); await screen.findByLabelText('Логин'); fireEvent.change(screen.getByLabelText('Логин'),{target:{value:'owner.test'}});fireEvent.change(screen.getByLabelText('Пароль'),{target:{value:'long-test-password'}});fireEvent.submit(screen.getByRole('button',{name:'Войти'}).closest('form')!);
    await screen.findByRole('button',{name:'Повторить исходный ответ'}); const before=checks; fireEvent.focus(window); await waitFor(()=>expect(checks).toBeGreaterThan(before)); await waitFor(()=>expect(screen.getByRole('button',{name:'Повторить исходный ответ'})).toBeEnabled()); fireEvent.click(screen.getByRole('button',{name:'Повторить исходный ответ'})); await ready(); expect(messagingApi.send).toHaveBeenCalledTimes(2);
    v.unmount(); const reloaded=render(<App/>); await ready(); expect(messagingApi.send).toHaveBeenCalledTimes(2); const reads=vi.mocked(messagingApi.connections).mock.calls.length; reloaded.unmount(); render(<App pathname="/ops/"/>); await screen.findByText('Проверка готовности пройдена'); expect(messagingApi.connections).toHaveBeenCalledTimes(reads); expect(screen.queryByRole('region',{name:'Переписка'})).toBeNull(); expect(localStorage.length+sessionStorage.length).toBe(0);
  });
  it.each(['billing','messaging','escalation','human-context'] as const)('current %s OWNER denial hides all owner panels and preserves a pending reply until explicit recovery',async source=>{
    vi.spyOn(api,'session').mockResolvedValue(session()); vi.spyOn(api,'businesses').mockResolvedValue([]);
    vi.spyOn(billingApi,'read').mockResolvedValue({...billing(),workspace_id:ws});
    vi.spyOn(billingApi,'audit').mockResolvedValue({items:[],next_cursor:null});
    vi.mocked(messagingApi.messages).mockResolvedValue(page(message(),photo()));
    const pending=deferred<SendReceipt>(); vi.mocked(messagingApi.send).mockImplementationOnce(()=>pending.promise).mockResolvedValue(receipt());
    render(<App/>); await ready(); await screen.findByTestId('current-contact');
    fireEvent.click(screen.getByRole('button',{name:'Открыть изображение'})); await screen.findByRole('img');
    await submit('Frozen reply through owner denial');
    if(source==='billing') {vi.mocked(billingApi.read).mockRejectedValueOnce(new BillingError(403,'ACCESS_DENIED'));fireEvent.click(screen.getByRole('button',{name:'Обновить подписку'}));}
    else if(source==='messaging') {vi.mocked(messagingApi.connections).mockRejectedValueOnce(new MessagingError(403,'ACCESS_DENIED'));fireEvent.click(screen.getByRole('button',{name:'Обновить подключения'}));}
    else if(source==='escalation') {vi.mocked(escalationApi.list).mockRejectedValueOnce(new EscalationError(403,'ACCESS_DENIED'));fireEvent.click(screen.getByRole('button',{name:'Обновить очередь'}));}
    else {vi.mocked(humanContextApi.read).mockRejectedValueOnce(new HumanContextError(403,'ACCESS_DENIED'));fireEvent.click(screen.getByRole('button',{name:'Обновить контекст'}));}
    await screen.findByText('Нет доступа к данным владельца');
    expect(screen.queryByRole('img')).toBeNull(); expect(screen.queryByTestId('current-contact')).toBeNull();
    expect(screen.queryByRole('region',{name:'Переписка'})).toBeNull(); expect(screen.queryByRole('region',{name:'Audit'})).toBeNull();
    expect(screen.queryByRole('region',{name:'Запросы владельцу'})).toBeNull();
    expect(screen.queryByDisplayValue('Frozen reply through owner denial')).toBeNull(); expect(api.session).toHaveBeenCalledTimes(1);
    await act(async()=>pending.resolve(receipt())); // A late202 cannot reopen the denied context.
    expect(screen.queryByRole('img')).toBeNull(); expect(messagingApi.send).toHaveBeenCalledTimes(1);
    vi.mocked(api.session).mockResolvedValue(session('recovered'));
    fireEvent.click(screen.getByRole('button',{name:'Проверить доступ заново'}));
    const replay=await screen.findByRole('button',{name:'Повторить исходный ответ'}); await waitFor(()=>expect(replay).toBeEnabled());
    expect(messagingApi.send).toHaveBeenCalledTimes(1); expect(screen.queryByRole('img')).toBeNull();
    fireEvent.click(replay); await ready(); const calls=vi.mocked(messagingApi.send).mock.calls;
    expect(calls).toHaveLength(2); expect(calls[1].slice(0,4)).toEqual(calls[0].slice(0,4)); expect(calls[1][4]).toBe('recovered');
  });
});

describe('M3 material refresh',()=>{
  it('removes an already displayed original image after material replacement',async()=>{
    const original=photo();vi.mocked(messagingApi.messages).mockResolvedValue(page(original));
    vi.mocked(messagingApi.grant).mockResolvedValue({url:'https://files.example/original?sig=loaded',expires_at:when});
    setup();await ready();fireEvent.click(screen.getByRole('button',{name:'Открыть изображение'}));
    const image=await screen.findByRole('img');fireEvent.load(image);expect(image).toBeVisible();
    vi.mocked(messagingApi.messages).mockResolvedValue(page({...original,version:'2',current:{schema_version:1,state:'VISIBLE',content_type:'PHOTO',text:'replacement',image_availability:'MEDIA_REPLACED_UNAVAILABLE',changed:true}}));
    fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'}));await screen.findByText('replacement');
    expect(screen.queryByRole('img')).toBeNull();expect(screen.queryByRole('button',{name:'Открыть изображение'})).toBeNull();expect(messagingApi.grant).toHaveBeenCalledTimes(1);
  });
  it('ignores a pending late grant after semantic version changes',async()=>{
    const original=photo();vi.mocked(messagingApi.messages).mockResolvedValue(page(original));
    const late=deferred<Awaited<ReturnType<typeof messagingApi.grant>>>();
    vi.mocked(messagingApi.grant).mockImplementationOnce(()=>late.promise);
    setup();await ready();fireEvent.click(screen.getByRole('button',{name:'Открыть изображение'}));
    const changed={...original,version:'2',current:{schema_version:1 as const,state:'VISIBLE' as const,content_type:'PHOTO' as const,text:'new caption',image_availability:'MEDIA_REPLACED_UNAVAILABLE' as const,changed:true}};
    vi.mocked(messagingApi.messages).mockResolvedValue(page(changed));fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'}));
    await screen.findByText('new caption');
    await act(async()=>late.resolve({url:'https://files.example/old?sig=late',expires_at:when}));
    expect(screen.queryByRole('img')).toBeNull();expect(screen.queryByRole('button',{name:'Открыть изображение'})).toBeNull();
    expect(messagingApi.grant).toHaveBeenCalledTimes(1);
  });
  it('replaces original text after edit and shows deleted state after refresh',async()=>{
    vi.mocked(messagingApi.messages).mockResolvedValue(page(message()));setup();await ready();
    vi.mocked(messagingApi.messages).mockResolvedValue(page({...message(),version:'2',current:{...message().current,text:'Edited current',changed:true}}));
    fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'}));await screen.findByText('Edited current');expect(screen.queryByText(message().text!)).toBeNull();
    vi.mocked(messagingApi.messages).mockResolvedValue(page({...message(),version:'3',current:{schema_version:1,state:'DELETED',content_type:null,text:null,image_availability:'HIDDEN',changed:true}}));
    fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'}));await screen.findByText('Сообщение удалено.');expect(screen.queryByText('Edited current')).toBeNull();
  });
});

describe('optional selected conversation portfolio slot',()=>{
  function slotView(){
    const portfolio=vi.fn((context:Pick<ReturnType<typeof conversation>,'business_id'|'client_id'|'conversation_id'>|null,canAnalyse:boolean,refresh:number)=><section data-testid="selected-portfolio"><span data-testid="portfolio-binding">{context?`${context.business_id}:${context.client_id}:${context.conversation_id}`:'Нет разговора'}</span><button disabled={!canAnalyse}>Новое действие для референса</button><span data-testid="portfolio-read-counter">{refresh}</span></section>);
    const props={session:session(),workspace:ws,recover:vi.fn(),expired:vi.fn(),portfolio};return {...render(<MessagingPanel {...props}/>),props,portfolio};
  }
  function ai(){
    const original=vi.mocked(humanContextApi.read).getMockImplementation()!;vi.mocked(humanContextApi.read).mockImplementation(async(c,signal)=>({...await original(c,signal),control_mode:'AI'}));vi.mocked(controlApi.read).mockImplementation(async c=>({...controlState(c),control_mode:'AI'}));
  }
  const action=()=>screen.getByRole('button',{name:'Новое действие для референса'});
  it('passes only selected Business/Client/Conversation and a read counter, with no selector or POST',async()=>{
    const other={...conversation(23),business_id:id(55)};vi.mocked(messagingApi.conversations).mockResolvedValue(page(conversation(),other));const v=slotView();await ready();expect(v.portfolio.mock.calls.at(-1)?.[0]).toEqual({business_id:conversation().business_id,client_id:conversation().client_id,conversation_id:conversationId});expect(action()).toBeDisabled();const before=Number(screen.getByTestId('portfolio-read-counter').textContent);fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'}));await waitFor(()=>expect(Number(screen.getByTestId('portfolio-read-counter').textContent)).toBeGreaterThan(before));fireEvent.click(screen.getByTestId(`conversation-${other.conversation_id}`));await waitFor(()=>expect(v.portfolio.mock.calls.at(-1)?.[0]).toEqual({business_id:other.business_id,client_id:other.client_id,conversation_id:other.conversation_id}));expect(messagingApi.send).not.toHaveBeenCalled();expect(controlApi.command).not.toHaveBeenCalled();expect(humanContextApi.reconcile).not.toHaveBeenCalled();
  });
  it('does not infer model permission before context GET or from an image, and allows only the current AI context',async()=>{
    ai();const late=deferred<HumanContextState>();vi.mocked(humanContextApi.read).mockReturnValueOnce(late.promise);vi.mocked(messagingApi.messages).mockResolvedValue(page(photo()));slotView();await ready();expect(action()).toBeDisabled();await act(async()=>late.resolve({...controlState(),control_mode:'AI',policy:'OFF_UNUSED',policy_epoch:'0',observation_epoch:'0',ingress_checkpoint:'0',input_state_hash:'a'.repeat(64),input_gap_limit_exceeded:false,has_unsequenced_context_input:false,current_revision:null,review_status:'POLICY_INACTIVE',context_blockers:['POLICY_INACTIVE'],resume_blockers:[],history_truncated:false,coverage_status:'UNCONFIRMED',pending_context_input:false,has_failed_context_input:false,unreviewed_failed_context_input:false,automation_work:{state:'IDLE',reason:null,job_id:null,turn_id:null,observed_at:when}}));await waitFor(()=>expect(action()).toBeEnabled());expect(controlApi.command).not.toHaveBeenCalled();expect(messagingApi.send).not.toHaveBeenCalled();
  });
  it('withholds a new model action for HUMAN and known native blockers even if mode AI is saved',async()=>{
    const v=slotView();await ready();expect(action()).toBeDisabled();const original=vi.mocked(humanContextApi.read).getMockImplementation()!;vi.mocked(humanContextApi.read).mockImplementation(async(c,signal)=>({...await original(c,signal),control_mode:'AI',policy:'PAUSED',policy_epoch:'1',review_status:'POLICY_PAUSED',context_blockers:['POLICY_PAUSED','CONTEXT_CONFIRMATION_REQUIRED'],resume_blockers:['POLICY_PAUSED','HUMAN_REQUIRED','CONTEXT_CONFIRMATION_REQUIRED']}));vi.mocked(controlApi.read).mockImplementation(async c=>({...controlState(c),control_mode:'AI'}));v.rerender(<MessagingPanel {...v.props} session={session('fresh')}/>);await screen.findByText('Сохранён режим AI; новые действия требуют сверки');expect(action()).toBeDisabled();expect(controlApi.command).not.toHaveBeenCalled();
  });
  it('blocks reference actions throughout pending and UNKNOWN manual-send without retrying it on history refresh',async()=>{
    ai();const pending=deferred<SendReceipt>();vi.mocked(messagingApi.send).mockReturnValueOnce(pending.promise);slotView();await ready();await waitFor(()=>expect(action()).toBeEnabled());await submit('Explicit manual text');expect(action()).toBeDisabled();await act(async()=>pending.reject(new TypeError('lost ACK')));expect(action()).toBeDisabled();fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'}));await waitFor(()=>expect(messagingApi.messages).toHaveBeenCalledTimes(2));expect(messagingApi.send).toHaveBeenCalledTimes(1);expect(controlApi.command).not.toHaveBeenCalled();expect(action()).toBeDisabled();
  });
  it('blocks reference actions throughout pending and UNKNOWN control without changing the frozen operation',async()=>{
    ai();const pending=deferred<ControlReceipt>();vi.mocked(controlApi.command).mockReturnValueOnce(pending.promise);slotView();await ready();await waitFor(()=>expect(action()).toBeEnabled());fireEvent.click(screen.getByRole('button',{name:'Забрать управление'}));expect(action()).toBeDisabled();const original=vi.mocked(controlApi.command).mock.calls[0];await act(async()=>pending.reject(new TypeError('lost control ACK')));fireEvent.click(screen.getByRole('button',{name:'Обновить режим'}));await waitFor(()=>expect(controlApi.read).toHaveBeenCalledTimes(2));expect(controlApi.command).toHaveBeenCalledTimes(1);expect(vi.mocked(controlApi.command).mock.calls[0]).toEqual(original);expect(action()).toBeDisabled();expect(messagingApi.send).not.toHaveBeenCalled();
  });
  it('blocks reference actions while owner reconciliation has a pending or UNKNOWN outcome',async()=>{
    const original=vi.mocked(humanContextApi.read).getMockImplementation()!;vi.mocked(humanContextApi.read).mockImplementation(async(c,signal)=>({...await original(c,signal),policy:'ON',policy_epoch:'1',review_status:'BOOTSTRAP_REQUIRED',context_blockers:['CONTEXT_CONFIRMATION_REQUIRED'],resume_blockers:['CONTEXT_CONFIRMATION_REQUIRED']}));const pending=deferred<ReconcileReceipt>();vi.mocked(humanContextApi.reconcile).mockReturnValueOnce(pending.promise);slotView();await ready();await screen.findByLabelText('Новый полный контекст');await waitFor(()=>expect(screen.getByRole('button',{name:'Обновить наблюдения'})).toBeEnabled());fireEvent.change(screen.getByLabelText('Новый полный контекст'),{target:{value:'Reviewed owner context'}});fireEvent.click(screen.getByLabelText('Подтверждаю полную замену или отзыв прежнего контекста'));fireEvent.click(screen.getByLabelText('Я сверил доступный контекст и существенные договорённости'));fireEvent.click(screen.getByRole('button',{name:'Сохранить сверенный контекст'}));expect(action()).toBeDisabled();await act(async()=>pending.reject(new TypeError('lost reconciliation ACK')));expect(action()).toBeDisabled();expect(humanContextApi.reconcile).toHaveBeenCalledTimes(1);expect(controlApi.command).not.toHaveBeenCalled();expect(messagingApi.send).not.toHaveBeenCalled();
  });
  it('drops the old slot immediately on Workspace/OWNER loss and ignores stale history completions',async()=>{
    const late=deferred<ReturnType<typeof page<Message>>>();vi.mocked(messagingApi.messages).mockReturnValueOnce(late.promise);const v=slotView();await screen.findByTestId('selected-portfolio');const otherWorkspace=id(91),otherConversation={...conversation(23),business_id:id(55)};vi.mocked(messagingApi.conversations).mockResolvedValue(page(otherConversation));v.rerender(<MessagingPanel {...v.props} workspace={otherWorkspace} session={{...session(),memberships:[{workspace_id:otherWorkspace,role:'OWNER',permissions:[]}]}}/>);expect(screen.queryByText(`${conversation().business_id}:${conversation().client_id}:${conversationId}`)).toBeNull();await waitFor(()=>expect(v.portfolio.mock.calls.at(-1)?.[0]?.conversation_id).toBe(otherConversation.conversation_id));await act(async()=>late.resolve(page(message(99,'Old private history'))));expect(screen.queryByText('Old private history')).toBeNull();v.rerender(<MessagingPanel {...v.props} session={{...session(),memberships:[{workspace_id:ws,role:'ADMIN',permissions:[]}]}}/>);expect(screen.queryByTestId('selected-portfolio')).toBeNull();expect(messagingApi.send).not.toHaveBeenCalled();
  });
});


describe('true outbound portfolio-photo and owner preview',()=>{
  const previewButton=()=>screen.getByRole('button',{name:'Посмотреть фото из портфолио'});
  const previewImage=()=>screen.queryByRole('img',{name:'Работа из портфолио в исходящем сообщении'});
  it('renders all real delivery states, source and exact caption without a photo composer or automatic reads',async()=>{
    const rows=(['PENDING','DISPATCHING','SENT','FAILED','UNKNOWN'] as const).map((status,i)=>portfolioPhoto(status,60+i));vi.mocked(messagingApi.messages).mockResolvedValue(page<Message>(...rows,message(),photo()));setup();await ready();
    for(const m of rows){const card=screen.getByTestId(`message-${m.message_id}`);expect(card).toHaveTextContent('Исходящее');expect(card.querySelector('.message-text')?.textContent).toBe(m.text);expect(card).toHaveTextContent('Фото из портфолио');}
    for(const text of ['В очереди','Отправка начата','Канал принял','Отправка отклонена','Результат неизвестен — повтора нет'])expect(screen.getAllByText(new RegExp(text)).length).toBeGreaterThan(0);
    expect(portfolioApi.preview).not.toHaveBeenCalled();expect(messagingApi.grant).not.toHaveBeenCalled();expect(messagingApi.send).not.toHaveBeenCalled();expect(screen.getByLabelText('Ручной текстовый ответ')).toBeEnabled();expect(screen.queryByRole('button',{name:/повторить фото|отправить фото|retry/i})).toBeNull();
  });
  it('uses only the selected conversation Business owner asset/version API, retains UNKNOWN and revokes a replaced or broken preview',async()=>{
    const m=portfolioPhoto('UNKNOWN');vi.mocked(messagingApi.messages).mockResolvedValue(page(m));setup();await ready();fireEvent.click(previewButton());await screen.findByRole('img');expect(portfolioApi.preview).toHaveBeenCalledWith(ws,conversation().business_id,{asset:m.portfolio.asset_id,version:m.portfolio.asset_version_id},expect.any(AbortSignal));expect(previewImage()).toHaveAttribute('src','blob:synthetic-owner-preview');expect(messagingApi.grant).not.toHaveBeenCalled();expect(screen.getByText(/Результат неизвестен — повтора нет/)).toBeVisible();
    fireEvent.click(previewButton());await screen.findByRole('img');expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:synthetic-owner-preview');fireEvent.error(previewImage()!);expect(previewImage()).toBeNull();expect(URL.revokeObjectURL).toHaveBeenCalledTimes(2);expect(messagingApi.send).not.toHaveBeenCalled();
  });
  it.each(['PORTFOLIO_UNAVAILABLE','DELETED','ORDER_UNCERTAIN','UNSUPPORTED_CONTENT'])('suppresses preview when current source becomes %s and never reuses its URL',async kind=>{
    const m=portfolioPhoto();vi.mocked(messagingApi.messages).mockResolvedValueOnce(page(m));setup();await ready();fireEvent.click(previewButton());await screen.findByRole('img');
    const next=kind==='PORTFOLIO_UNAVAILABLE'?{...m,current:{...m.current,image_availability:'PORTFOLIO_UNAVAILABLE' as const}}:{...m,version:'2',current:{schema_version:2 as const,state:kind as 'DELETED'|'ORDER_UNCERTAIN'|'UNSUPPORTED_CONTENT',content_type:null,text:null,image_availability:'HIDDEN' as const,changed:true}};
    vi.mocked(messagingApi.messages).mockResolvedValue(page(next));fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'}));await ready();expect(previewImage()).toBeNull();expect(screen.queryByRole('button',{name:'Посмотреть фото из портфолио'})).toBeNull();expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:synthetic-owner-preview');expect(portfolioApi.preview).toHaveBeenCalledTimes(1);
  });
  it.each(['workspace','conversation','session','owner','unmount'])('revokes the object URL on %s transition',async kind=>{
    vi.mocked(messagingApi.messages).mockResolvedValue(page(portfolioPhoto()));vi.mocked(messagingApi.conversations).mockResolvedValue(page(conversation(),conversation(10)));const v=setup();await ready();fireEvent.click(previewButton());await screen.findByRole('img');
    await act(async()=>{if(kind==='workspace')v.rerender(<MessagingPanel {...v.props} workspace={id(90)} session={{...session(),memberships:[{workspace_id:id(90),role:'OWNER',permissions:[]}]}}/>);else if(kind==='conversation')fireEvent.click(screen.getByTestId(`conversation-${id(10)}`));else if(kind==='session')newSession(v);else if(kind==='owner')v.rerender(<MessagingPanel {...v.props} session={{...session(),memberships:[{workspace_id:ws,role:'ADMIN',permissions:[]}]}}/>);else v.unmount();});
    expect(previewImage()).toBeNull();expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:synthetic-owner-preview');
  });
  it.each(['workspace','conversation','session','unavailable'])('aborts and ignores stale async owner bytes after %s, with no ObjectURL allocation',async kind=>{
    const pending=deferred<Blob>();vi.mocked(portfolioApi.preview).mockReturnValueOnce(pending.promise);vi.mocked(messagingApi.messages).mockResolvedValue(page(portfolioPhoto()));vi.mocked(messagingApi.conversations).mockResolvedValue(page(conversation(),conversation(10)));const v=setup();await ready();fireEvent.click(previewButton());const signal=vi.mocked(portfolioApi.preview).mock.calls[0][3]!;
    if(kind==='workspace')v.rerender(<MessagingPanel {...v.props} session={null} workspace=""/>);else if(kind==='session')newSession(v);else if(kind==='conversation')fireEvent.click(screen.getByTestId(`conversation-${id(10)}`));else{const m=portfolioPhoto();vi.mocked(messagingApi.messages).mockResolvedValue(page({...m,current:{...m.current,image_availability:'PORTFOLIO_UNAVAILABLE'}}));fireEvent.click(screen.getByRole('button',{name:'Обновить сообщения'}));}
    expect(signal.aborted).toBe(true);await act(async()=>pending.resolve(new Blob(['late'],{type:'image/png'})));expect(previewImage()).toBeNull();expect(URL.createObjectURL).not.toHaveBeenCalled();expect(v.props.expired).not.toHaveBeenCalled();
  });
  it.each([401,403,409,404])('clears earlier bytes before an owner preview %s and handles the current authorization',async status=>{
    vi.mocked(messagingApi.messages).mockResolvedValue(page(portfolioPhoto()));const v=setup();await ready();fireEvent.click(previewButton());await screen.findByRole('img');vi.mocked(portfolioApi.preview).mockRejectedValue(new PortfolioError(status,status===401?'SESSION_REQUIRED':status===403?'ACCESS_DENIED':status===409?'SOURCE_STALE':'NOT_FOUND'));fireEvent.click(previewButton());await waitFor(()=>expect(portfolioApi.preview).toHaveBeenCalledTimes(2));expect(previewImage()).toBeNull();expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:synthetic-owner-preview');if(status===401)expect(v.props.expired).toHaveBeenCalledTimes(1);else if(status===403)await screen.findByText('Нет доступа к переписке');else await screen.findByText(/Источник портфолио недоступен. Обновите сообщения/);expect(messagingApi.send).not.toHaveBeenCalled();
  });
  it.each([401,403,409])('ignores a late owner preview %s after a new session without expiring or denying it',async status=>{
    const pending=deferred<Blob>();vi.mocked(portfolioApi.preview).mockReturnValueOnce(pending.promise);vi.mocked(messagingApi.messages).mockResolvedValue(page(portfolioPhoto()));const v=setup();await ready();fireEvent.click(previewButton());await act(async()=>newSession(v));await ready();await act(async()=>pending.reject(new PortfolioError(status,status===401?'SESSION_REQUIRED':status===403?'ACCESS_DENIED':'SOURCE_STALE')));expect(previewImage()).toBeNull();expect(URL.createObjectURL).not.toHaveBeenCalled();expect(v.props.expired).not.toHaveBeenCalled();expect(v.props.recover).not.toHaveBeenCalled();expect(screen.queryByText('Нет доступа к переписке')).toBeNull();expect(screen.getByLabelText('Ручной текстовый ответ')).toBeEnabled();
  });
});
