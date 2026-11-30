import {render, screen, within} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {afterEach, expect, test, vi} from 'vitest';
import {PaymentReconciliationReview} from './PaymentReconciliationReview';

afterEach(() => vi.unstubAllGlobals());

test('refreshes the received amount and overpayment on the same owner review', async () => {
  const id = '018f0000-0000-7000-8000-000000000001';
  const review = {
    id, amount_minor: 50_000, overpaid_minor: 0, currency: 'RUB',
    reason: 'PAID_HOLD_NOT_CONFIRMED', booking_issue: 'HOLD_EXPIRED',
    hold_id: '018f0000-0000-7000-8000-000000000002',
    visit_start: '2026-11-30T09:00:00Z', timezone: 'Asia/Novosibirsk',
  };
  const fetch = vi.fn()
    .mockResolvedValueOnce(Response.json({items: [review], next_cursor: null}))
    .mockResolvedValueOnce(Response.json({
      items: [{...review, amount_minor: 100_000, overpaid_minor: 50_000}], next_cursor: null,
    }));
  vi.stubGlobal('fetch', fetch);
  const scope = {workspace: '018f0000-0000-7000-8000-000000000003', business: '018f0000-0000-7000-8000-000000000004'};
  render(<PaymentReconciliationReview scope={scope} expired={vi.fn()}/>);

  await screen.findByText('Получено 500 ₽');
  expect(screen.getByRole('listitem')).toHaveAttribute('data-review-id', id);
  expect(screen.queryByText(/Переплата/)).toBeNull();

  await userEvent.click(screen.getByRole('button', {name: 'Обновить поступления'}));
  await screen.findByText('Получено 1 000 ₽');
  const row = screen.getByRole('listitem');
  expect(row).toHaveAttribute('data-review-id', id);
  expect(within(row).getByText('Переплата 500 ₽')).toBeVisible();
  expect(within(row).getByText('Срок удержания истёк.')).toBeVisible();
  expect(fetch.mock.calls.map(([path]) => path)).toEqual(Array(2).fill(
    `/api/v1/workspaces/${scope.workspace}/businesses/${scope.business}/payment-reconciliation-reviews`,
  ));
});
