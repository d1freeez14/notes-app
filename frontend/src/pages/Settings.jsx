import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import { clearToken } from '../auth.js';
import { useLang } from '../i18n.jsx';

export default function Settings() {
  const { t } = useLang();
  const navigate = useNavigate();

  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [pwError, setPwError] = useState(null);
  const [pwOk, setPwOk] = useState(false);

  const [deletePw, setDeletePw] = useState('');
  const [deleteError, setDeleteError] = useState(null);

  const [account, setAccount] = useState(null);
  const [chatIdInput, setChatIdInput] = useState('');
  const [tgError, setTgError] = useState(null);
  const [tgOk, setTgOk] = useState(null);

  useEffect(() => {
    api.getAccount().then(setAccount).catch((err) => setTgError(err.message));
  }, []);

  const linkTelegram = async (e) => {
    e.preventDefault();
    setTgError(null);
    setTgOk(null);
    try {
      const updated = await api.linkTelegram(chatIdInput.trim());
      setAccount(updated);
      setChatIdInput('');
      setTgOk(t('settings.telegramSaved'));
    } catch (err) {
      setTgError(err.message);
    }
  };

  const unlinkTelegram = async () => {
    setTgError(null);
    setTgOk(null);
    try {
      const updated = await api.unlinkTelegram();
      setAccount(updated);
      setTgOk(t('settings.telegramUnlinked'));
    } catch (err) {
      setTgError(err.message);
    }
  };

  const toggleNotifications = async (enabled) => {
    setTgError(null);
    setTgOk(null);
    try {
      const updated = await api.setNotifications(enabled);
      setAccount(updated);
    } catch (err) {
      setTgError(err.message);
    }
  };

  const sendTest = async () => {
    setTgError(null);
    setTgOk(null);
    try {
      await api.sendTestReminder();
      setTgOk(t('settings.telegramTestSent'));
    } catch (err) {
      setTgError(err.message);
    }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    setPwError(null);
    setPwOk(false);
    try {
      await api.changePassword(currentPw, newPw);
      setPwOk(true);
      setCurrentPw('');
      setNewPw('');
    } catch (err) {
      setPwError(err.message);
    }
  };

  const deleteAccount = async (e) => {
    e.preventDefault();
    setDeleteError(null);
    if (!window.confirm(t('settings.confirmDelete'))) return;
    try {
      await api.deleteAccount(deletePw);
      clearToken();
      navigate('/login', { replace: true });
    } catch (err) {
      setDeleteError(err.message);
    }
  };

  return (
    <div className="settings-page">
      <h1>{t('settings.title')}</h1>

      <section className="settings-card">
        <h2>{t('settings.changePasswordTitle')}</h2>
        <form onSubmit={changePassword}>
          <label>
            {t('settings.currentPassword')}
            <input
              type="password"
              value={currentPw}
              onChange={(e) => setCurrentPw(e.target.value)}
              required
              autoComplete="current-password"
            />
          </label>
          <label>
            {t('settings.newPassword')}
            <input
              type="password"
              value={newPw}
              onChange={(e) => setNewPw(e.target.value)}
              required
              minLength={6}
              autoComplete="new-password"
            />
          </label>
          {pwError && <div className="error">{pwError}</div>}
          {pwOk && <div className="success">{t('settings.passwordChanged')}</div>}
          <button type="submit" className="btn btn-primary">{t('settings.submit')}</button>
        </form>
      </section>

      <section className="settings-card">
        <h2>{t('settings.telegramTitle')}</h2>
        <p className="settings-hint">{t('settings.telegramHint')}</p>

        {account?.telegram_chat_id ? (
          <>
            <p>{t('settings.telegramLinked', { chatId: account.telegram_chat_id })}</p>
            <label className="settings-toggle">
              <input
                type="checkbox"
                checked={account.notifications_enabled}
                onChange={(e) => toggleNotifications(e.target.checked)}
              />
              {t('settings.notificationsToggle')}
            </label>
            <div className="settings-actions">
              <button type="button" className="btn" onClick={sendTest}>
                {t('settings.telegramTest')}
              </button>
              <button type="button" className="btn btn-danger" onClick={unlinkTelegram}>
                {t('settings.telegramUnlink')}
              </button>
            </div>
          </>
        ) : (
          <form onSubmit={linkTelegram}>
            <p>{t('settings.telegramNotLinked')}</p>
            <label>
              {t('settings.telegramChatId')}
              <input
                type="text"
                value={chatIdInput}
                onChange={(e) => setChatIdInput(e.target.value)}
                placeholder={t('settings.telegramChatIdPlaceholder')}
                required
              />
            </label>
            <button type="submit" className="btn btn-primary">{t('settings.telegramLink')}</button>
          </form>
        )}
        {tgError && <div className="error">{tgError}</div>}
        {tgOk && <div className="success">{tgOk}</div>}
      </section>

      <section className="settings-card danger">
        <h2>{t('settings.dangerZone')}</h2>
        <h3>{t('settings.deleteAccountTitle')}</h3>
        <p className="settings-hint">{t('settings.deleteAccountHint')}</p>
        <form onSubmit={deleteAccount}>
          <label>
            {t('settings.confirmPassword')}
            <input
              type="password"
              value={deletePw}
              onChange={(e) => setDeletePw(e.target.value)}
              required
              autoComplete="current-password"
            />
          </label>
          {deleteError && <div className="error">{deleteError}</div>}
          <button type="submit" className="btn btn-danger">{t('settings.deleteAccount')}</button>
        </form>
      </section>
    </div>
  );
}
