import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';

vi.mock('../api.js', () => ({
  api: {
    getAccount: vi.fn(),
    linkTelegram: vi.fn(),
    unlinkTelegram: vi.fn(),
    setNotifications: vi.fn(),
    sendTestReminder: vi.fn(),
    changePassword: vi.fn(),
    deleteAccount: vi.fn(),
  },
  ApiError: class ApiError extends Error {},
}));

import Settings from './Settings.jsx';
import { api } from '../api.js';
import { LangProvider } from '../i18n.jsx';

function renderSettings() {
  return render(
    <LangProvider>
      <MemoryRouter>
        <Settings />
      </MemoryRouter>
    </LangProvider>
  );
}

describe('Settings — Telegram reminders', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('shows the link form when Telegram is not linked and links a chat', async () => {
    api.getAccount.mockResolvedValue({
      username: 'demo',
      telegram_chat_id: null,
      notifications_enabled: false,
    });
    api.linkTelegram.mockResolvedValue({
      username: 'demo',
      telegram_chat_id: '123456',
      notifications_enabled: false,
    });

    const user = userEvent.setup();
    renderSettings();

    expect(await screen.findByText('Telegram reminders')).toBeInTheDocument();
    const input = screen.getByLabelText(/Telegram chat ID/i);
    await user.type(input, '123456');
    await user.click(screen.getByRole('button', { name: 'Link Telegram' }));

    expect(api.linkTelegram).toHaveBeenCalledWith('123456');
    expect(await screen.findByText('Telegram chat linked.')).toBeInTheDocument();
  });

  it('shows status, toggle and test button when linked', async () => {
    api.getAccount.mockResolvedValue({
      username: 'demo',
      telegram_chat_id: '999',
      notifications_enabled: true,
    });
    api.sendTestReminder.mockResolvedValue({ ok: true });

    const user = userEvent.setup();
    renderSettings();

    expect(await screen.findByText('Linked (chat ID 999).')).toBeInTheDocument();
    expect(screen.getByRole('checkbox')).toBeChecked();

    await user.click(screen.getByRole('button', { name: 'Send a test message' }));
    expect(api.sendTestReminder).toHaveBeenCalled();
    expect(await screen.findByText('Test message sent — check Telegram.')).toBeInTheDocument();
  });

  it('unlinks Telegram and returns to the link form', async () => {
    api.getAccount.mockResolvedValue({
      username: 'demo',
      telegram_chat_id: '999',
      notifications_enabled: true,
    });
    api.unlinkTelegram.mockResolvedValue({
      username: 'demo',
      telegram_chat_id: null,
      notifications_enabled: false,
    });

    const user = userEvent.setup();
    renderSettings();

    await user.click(await screen.findByRole('button', { name: 'Unlink' }));
    expect(api.unlinkTelegram).toHaveBeenCalled();
    expect(await screen.findByText('Telegram unlinked.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Link Telegram' })).toBeInTheDocument();
  });
});
