import {afterEach,expect,it,vi} from 'vitest';
import {availability,bookingView,cancelledBooking,confirmedBooking,heldBooking,schedulingScope as scope} from './intake-fixtures.test-helper';
import {parseAvailability,parseSessionBooking,schedulingApi} from './scheduling-api';

afterEach(()=>vi.unstubAllGlobals());

it('reads the exact accepted session and posts a dated owner exception with CSRF',async()=>{
 const view=availability(),date=view.date;
 const closed=availability(scope,{reason:'DATE_CLOSED',exception:{date,windows:[]}});
 const fetch=vi.fn().mockResolvedValueOnce(Response.json(view)).mockResolvedValueOnce(Response.json(closed));
 vi.stubGlobal('fetch',fetch);
 const {signal}=new AbortController();
 expect(await schedulingApi.preview(scope,date,signal)).toEqual(view);
 const change={action:'exception' as const,date,windows:[],expected_version:view.schedule_version};
 expect(await schedulingApi.change(scope,date,change,'synthetic-csrf',signal)).toEqual(closed);
 const path=`/api/v1/workspaces/${scope.workspace}/businesses/${scope.business}/intake/conversations/${scope.conversation}/service-requests/${scope.request}/sessions/${scope.session}/availability`;
 const query=`client_id=${scope.client}&quote_id=${scope.quote}&order_id=${scope.order}`;
 expect(fetch.mock.calls[0][0]).toBe(`${path}?${query}&date=${date}`);
 expect(fetch.mock.calls[0][1]).toMatchObject({credentials:'include',cache:'no-store'});
 expect(fetch.mock.calls[0][1].method).toBeUndefined();
 expect(fetch.mock.calls[1][0]).toBe(`${path}?${query}`);
 expect(fetch.mock.calls[1][1]).toMatchObject({method:'POST',credentials:'include',headers:{'X-CSRF-Token':'synthetic-csrf','Content-Type':'application/json'}});
 expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual(change);
});

it('preserves the stale-state code only for the matching conflict response',async()=>{
 const view=availability(),{date,schedule_version}=view;
 const fetch=vi.fn()
  .mockResolvedValueOnce(Response.json({error:{code:'STALE_STATE'}},{status:409}))
  .mockResolvedValueOnce(Response.json({error:{code:'NEEDS_CLARIFICATION'}},{status:409}));
 vi.stubGlobal('fetch',fetch);
 const change={action:'exception' as const,date,windows:[],expected_version:schedule_version};
 const send=()=>schedulingApi.change(scope,date,change,'synthetic-csrf',new AbortController().signal);
 await expect(send()).rejects.toMatchObject({status:409,code:'STALE_STATE'});
 await expect(send()).rejects.toMatchObject({status:409,code:'SCHEDULING_REQUEST_FAILED'});
});

it('rejects projections for the wrong work, the wrong date or invalid absolute intervals',()=>{
 const view=availability();
 for(const field of ['request_id','quote_id','order_id','session_id'] as const){
  expect(()=>parseAvailability({...view,[field]:scope.workspace},scope)).toThrow('INVALID_RESPONSE');
 }
 for(const schedule_version of [undefined,1,-1,1.5,Number.MAX_SAFE_INTEGER+1,'0']){
  expect(()=>parseAvailability({...view,schedule_version},scope)).toThrow('INVALID_RESPONSE');
 }
 expect(()=>parseAvailability(view,scope,'2026-11-27')).toThrow('INVALID_RESPONSE');
 expect(()=>parseAvailability({...view,reason:null,windows:[{
  visit_start:`${view.date}T10:15:00+07:00`,visit_end:`${view.date}T11:20:00+07:00`,
  busy_start:`${view.date}T10:05:00+07:00`,busy_end:`${view.date}T10:50:00+07:00`,
 }]},scope)).toThrow('INVALID_RESPONSE');
});

it('reads booking only for the scoped session and decodes the canonical status',async()=>{
 const view=bookingView(scope,confirmedBooking);
 const fetch=vi.fn().mockResolvedValue(Response.json(view));
 vi.stubGlobal('fetch',fetch);
 expect(await schedulingApi.booking(scope,new AbortController().signal)).toEqual(view);
 expect(fetch).toHaveBeenCalledExactlyOnceWith(
  `/api/v1/workspaces/${scope.workspace}/businesses/${scope.business}/intake/conversations/${scope.conversation}/service-requests/${scope.request}/sessions/${scope.session}/booking?client_id=${scope.client}&quote_id=${scope.quote}&order_id=${scope.order}`,
  expect.objectContaining({credentials:'include',cache:'no-store',signal:expect.any(AbortSignal)}),
 );
 for(const status of [null,heldBooking,{...heldBooking,outcome:'EXPIRED'}] as const){
  expect(parseSessionBooking(bookingView(scope,status),scope).booking).toEqual(status);
 }
});

it('rejects booking projections for another work and inconsistent outcomes or intervals',()=>{
 const view=bookingView(scope,confirmedBooking);
 for(const field of ['request_id','quote_id','order_id','session_id'] as const){
  expect(()=>parseSessionBooking({...view,[field]:scope.workspace},scope)).toThrow('INVALID_RESPONSE');
 }
 for(const booking of [
  {...confirmedBooking,expires_at:heldBooking.expires_at},
  {...heldBooking,appointment_id:confirmedBooking.appointment_id},
  {...heldBooking,expires_at:'not-a-time'},
  {...confirmedBooking,date:'2026-11-28'},
  {...confirmedBooking,busy_end:confirmedBooking.visit_start},
 ])expect(()=>parseSessionBooking({...view,booking},scope)).toThrow('INVALID_RESPONSE');
});

it('reads the successor and accepts only cancelled visits in the booking history',()=>{
 const moved={...confirmedBooking,hold_id:null,previous_appointment_id:cancelledBooking.appointment_id,
  appointment_id:'018f0000-0000-7000-8000-000000000045',reschedule_option_id:'018f0000-0000-7000-8000-000000000046'};
 const view=bookingView(scope,moved,[cancelledBooking]);
 expect(parseSessionBooking(view,scope)).toEqual(view);
 expect(()=>parseSessionBooking({...view,history:[confirmedBooking]},scope)).toThrow('INVALID_RESPONSE');
 expect(()=>parseSessionBooking({...view,booking:{...moved,previous_appointment_id:null}},scope)).toThrow('INVALID_RESPONSE');
});

it('reads required prepayment independently of the booking outcome',()=>{
 for(const booking of [confirmedBooking,heldBooking]){
  const view={...bookingView(scope,booking),requires_prepayment:true};
  expect(parseSessionBooking(view,scope)).toEqual(view);
  for(const requires_prepayment of [false,null,'true']){
   expect(()=>parseSessionBooking({...view,requires_prepayment},scope)).toThrow('INVALID_RESPONSE');
  }
 }
});
