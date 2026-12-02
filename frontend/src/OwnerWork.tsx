import {clientLabel} from './owner-calendar-api';
import {useEffect, useRef, useState} from 'react';
import {DraftCard} from './IntakePanel';
import {IntakeError, intakeApi} from './intake-api';
import type {ServiceRequestDraft} from './intake-api';
import {OwnerAppointmentActions} from './OwnerCalendarActions';
import {QuotePanel} from './QuotePanel';
import type {SchedulingScope} from './scheduling-api';
import type {PaymentBookingReview} from './SessionBooking';

type Props = {scope: SchedulingScope; label?: string; csrf: string; expired: () => void; close: () => void} & (
  {calendar: {date: string; version: string; refresh: number; changed: () => void}; paymentReview?: never} |
  {paymentReview: PaymentBookingReview; calendar?: never}
);

export function OwnerWork({scope, label, csrf, expired, close, calendar, paymentReview}: Props) {
  const [draft, setDraft] = useState<ServiceRequestDraft | null>(null);
  const [error, setError] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    heading.current?.focus();
    const controller = new AbortController();
    const {signal} = controller;
    void intakeApi.draft(scope, scope.request, signal).then(result => {
      if (!signal.aborted) setDraft(result);
    }).catch(cause => {
      if (signal.aborted) return;
      if (cause instanceof IntakeError && cause.status === 401) expired();
      setError('Не удалось открыть эту работу.');
    });
    return () => controller.abort();
  }, [scope, expired]);

  return <section className="calendar-work" aria-label={calendar ? 'Работа из календаря' : 'Работа из поступления'}>
    <div className="billing-heading">
      <div>
        <h3 ref={heading} tabIndex={-1}>{label ?? draft?.service_name ?? 'Работа'}</h3>
        <p className="muted">{clientLabel(scope.client)}</p>
      </div>
      <button className="secondary" type="button" onClick={close}>Закрыть работу</button>
    </div>
    {error && <p role="alert" className="error">{error}</p>}
    {!error && !draft && <p role="status">Открываем работу…</p>}
    {draft && <DraftCard draft={draft} linkedSources={false}>
      <QuotePanel scope={scope} draft={draft} refresh="" approvalChange={null} csrf={csrf} expired={expired}
        calendar={calendar && {...calendar, expected: scope, actions: booking =>
          <OwnerAppointmentActions key={calendar.date} scope={scope} booking={booking} date={calendar.date}
            csrf={csrf} changed={calendar.changed} expired={expired}/>}}
        paymentReview={paymentReview && {...paymentReview, expected: scope}}/>
    </DraftCard>}
  </section>;
}
