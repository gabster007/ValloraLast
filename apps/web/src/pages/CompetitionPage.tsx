import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { AxiosError } from 'axios';
import { createCompetition, deleteCompetition, getAuthMe, getCompetitionPerformance, joinCompetition, listCompetitions, listWallets } from '../api/client';
import CompetitionChart from '../components/CompetitionChart';
import { getCurrentUser, isAuthConfigured } from '../lib/auth';

type Wallet = { id: string; name: string };

export default function CompetitionPage() {
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const [competitionName, setCompetitionName] = useState('Friends Cup');
  const [joinCode, setJoinCode] = useState('');
  const [selectedWalletId, setSelectedWalletId] = useState('');
  const [selectedCompetitionId, setSelectedCompetitionId] = useState('');
  const [feedback, setFeedback] = useState('');

  const walletsQuery = useQuery({ queryKey: ['wallets'], queryFn: () => listWallets(), retry: 0 });
  const wallets = useMemo(() => (((walletsQuery.data?.items || []) as Wallet[]) || []), [walletsQuery.data]);
  const authMeQuery = useQuery({ queryKey: ['auth-me'], queryFn: () => getAuthMe(), retry: 0 });

  const competitionsQuery = useQuery({ queryKey: ['competitions'], queryFn: () => listCompetitions(), retry: 0 });
  const competitions = useMemo(() => competitionsQuery.data || [], [competitionsQuery.data]);
  const selectedCompetition = useMemo(
    () => competitions.find((c) => c.id === selectedCompetitionId) || competitions[0],
    [competitions, selectedCompetitionId]
  );
  const selectedWallet = useMemo(() => wallets.find((w) => w.id === selectedWalletId), [wallets, selectedWalletId]);

  useEffect(() => {
    if (!selectedWalletId && wallets.length) setSelectedWalletId(wallets[0].id);
  }, [selectedWalletId, wallets]);

  useEffect(() => {
    const codeFromUrl = searchParams.get('competition_code');
    if (codeFromUrl) setJoinCode(codeFromUrl.toUpperCase());
  }, [searchParams]);

  useEffect(() => {
    if (!selectedCompetitionId && competitions.length) setSelectedCompetitionId(competitions[0].id);
  }, [competitions, selectedCompetitionId]);

  const competitionPerfQuery = useQuery({
    queryKey: ['competition-performance', selectedCompetition?.id],
    queryFn: () => (selectedCompetition ? getCompetitionPerformance(selectedCompetition.id, '1y') : Promise.resolve(null)),
    enabled: !!selectedCompetition,
    retry: 0
  });

  const createCompetitionMutation = useMutation({
    mutationFn: () => {
      if (!selectedWalletId) throw new Error('Select wallet first');
      return createCompetition({ name: competitionName, wallet_id: selectedWalletId });
    },
    onSuccess: async (created) => {
      if (!created?.id) {
        setFeedback('Create failed: empty response');
        return;
      }
      setFeedback(`Competition created: ${created.code}`);
      queryClient.setQueryData(['competitions'], (prev: unknown) => {
        const arr = Array.isArray(prev) ? (prev as Array<Record<string, unknown>>) : [];
        return [created, ...arr.filter((x) => String(x.id) !== created.id)];
      });
      await queryClient.invalidateQueries({ queryKey: ['competitions'] });
      setSelectedCompetitionId(created.id);
    },
    onError: (error: AxiosError<{ detail?: string }>) => {
      setFeedback(`Create failed: ${error.response?.data?.detail || error.message}`);
    }
  });

  const joinCompetitionMutation = useMutation({
    mutationFn: () => {
      if (!selectedWalletId) throw new Error('Select wallet first');
      const code = joinCode.trim().toUpperCase();
      if (!code) throw new Error('Enter competition code');
      return joinCompetition({ code, wallet_id: selectedWalletId });
    },
    onSuccess: async (joined) => {
      if (!joined?.id) {
        setFeedback('Join failed: empty response');
        return;
      }
      const backendUserId = authMeQuery.data?.user_id || '';
      const backendParticipant = joined.participants?.find((p) => p.user_id === backendUserId);
      const alreadyOnSameWallet = !!backendParticipant && backendParticipant.wallet_id === selectedWalletId;
      if (!backendParticipant && backendUserId) {
        setFeedback('Join request completed, but backend authenticated another session user. Please logout/login and try again.');
      } else {
        setFeedback(alreadyOnSameWallet ? `Already in competition ${joined.code} with wallet ${selectedWallet?.name || ''}` : `Joined competition: ${joined.code}`);
      }
      queryClient.setQueryData(['competitions'], (prev: unknown) => {
        const arr = Array.isArray(prev) ? (prev as Array<Record<string, unknown>>) : [];
        return [joined, ...arr.filter((x) => String(x.id) !== joined.id)];
      });
      await queryClient.invalidateQueries({ queryKey: ['competitions'] });
      await queryClient.invalidateQueries({ queryKey: ['competition-performance'] });
      setSelectedCompetitionId(joined.id);
      await competitionsQuery.refetch();
      setJoinCode('');
    },
    onError: (error: AxiosError<{ detail?: string }>) => {
      setFeedback(`Join failed: ${error.response?.data?.detail || error.message}`);
    }
  });

  const deleteCompetitionMutation = useMutation({
    mutationFn: (competitionId: string) => deleteCompetition(competitionId),
    onSuccess: async () => {
      setFeedback('Competition deleted.');
      await queryClient.invalidateQueries({ queryKey: ['competitions'] });
      await queryClient.invalidateQueries({ queryKey: ['competition-performance'] });
      setSelectedCompetitionId('');
    },
    onError: (error: AxiosError<{ detail?: string }>) => {
      setFeedback(`Delete failed: ${error.response?.data?.detail || error.message}`);
    }
  });

  const userQuery = useQuery({ queryKey: ['current-user'], queryFn: () => getCurrentUser(), retry: 0 });
  const user = userQuery.data;

  if (!isAuthConfigured()) {
    return <div className="rounded-xl border border-slate-800 bg-panel p-6 text-sm text-amber-300">Appwrite not configured. Set `VITE_APPWRITE_ENDPOINT` and `VITE_APPWRITE_PROJECT_ID` to enable competitions per user.</div>;
  }

  if (!user) {
    return (
      <div className="rounded-xl border border-slate-800 bg-panel p-6 text-sm">
        Login is required to use competitions.
        <Link to="/login" className="ml-2 underline">Go to login</Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold">Friends Competition</h2>
      {feedback ? <div className="rounded border border-slate-700 bg-slate-900 px-3 py-2 text-sm">{feedback}</div> : null}
      {authMeQuery.data ? (
        <div className="text-xs text-muted">
          API user: {authMeQuery.data.user_id.slice(0, 12)} | tenant: {authMeQuery.data.tenant_id}
        </div>
      ) : null}

      <div className="rounded-xl border border-slate-800 bg-panel p-4">
        <label className="mb-2 block text-sm text-muted">Wallet for competition</label>
        <select
          value={selectedWalletId}
          onChange={(e) => setSelectedWalletId(e.target.value)}
          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">Select wallet</option>
          {wallets.map((w) => (
            <option key={w.id} value={w.id}>
              {w.name}
            </option>
          ))}
        </select>
        <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-3">
          {wallets.map((w) => (
            <button
              key={w.id}
              type="button"
              onClick={() => setSelectedWalletId(w.id)}
              className={`rounded border p-2 text-left text-xs ${selectedWalletId === w.id ? 'border-accent bg-slate-900' : 'border-slate-800 bg-slate-950/60'}`}
            >
              <div className="font-medium">{w.name}</div>
              <div className="text-muted">{w.id.slice(0, 8)}</div>
            </button>
          ))}
        </div>
      </div>

      <div className="rounded-xl border border-slate-800 bg-panel p-4">
        <label className="mb-2 block text-sm text-muted">My Competitions</label>
        <select value={selectedCompetition?.id || ''} onChange={(e) => setSelectedCompetitionId(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm">
          {competitions.length ? competitions.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.code})</option>) : <option value="">No competitions yet</option>}
        </select>
        {!competitions.length ? <div className="mt-2 text-xs text-muted">After joining, the competition appears here automatically.</div> : null}
        <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-2">
          {competitions.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => setSelectedCompetitionId(c.id)}
              className={`rounded border p-2 text-left text-xs ${selectedCompetition?.id === c.id ? 'border-accent bg-slate-900' : 'border-slate-800 bg-slate-950/60'}`}
            >
              <div className="font-medium">{c.name}</div>
              <div className="text-muted">Code: {c.code}</div>
              <div className="text-muted">Participants: {(c.participants || []).length}</div>
            </button>
          ))}
        </div>
        {selectedCompetition ? (
          <div className="mt-3 rounded border border-slate-800 p-3 text-xs">
            <div>Name: {selectedCompetition.name}</div>
            <div>Code: {selectedCompetition.code}</div>
            <div>Participants: {(selectedCompetition.participants || []).length}</div>
            <div>Owner: {selectedCompetition.owner_user_id.slice(0, 8)}</div>
            {selectedCompetition.owner_user_id === user.id ? (
              <button
                type="button"
                onClick={() => deleteCompetitionMutation.mutate(selectedCompetition.id)}
                className="mt-2 rounded border border-rose-800 px-2 py-1 text-xs text-rose-300"
              >
                Delete Competition
              </button>
            ) : null}
          </div>
        ) : null}
      </div>

      <div className="grid grid-cols-2 gap-4 rounded-xl border border-slate-800 bg-panel p-4">
        <div className="space-y-2">
          <h3 className="text-sm font-medium">Create Competition</h3>
          <input value={competitionName} onChange={(e) => setCompetitionName(e.target.value)} className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
          <button
            type="button"
            disabled={!selectedWalletId}
            onClick={() => createCompetitionMutation.mutate()}
            className="rounded-lg border border-slate-700 px-3 py-2 text-sm disabled:opacity-50"
          >
            Create
          </button>
          {!selectedWalletId ? <div className="text-xs text-amber-300">Select a wallet first.</div> : null}
          {selectedCompetition ? (
            <div className="rounded border border-slate-800 p-2 text-xs">
              <div>Code: {selectedCompetition.code}</div>
              <div className="break-all">Invite: {selectedCompetition.join_url}</div>
              <img src={selectedCompetition.qr_code_url} alt="Competition QR" className="mt-2 h-28 w-28 rounded border border-slate-800" />
            </div>
          ) : null}
        </div>

        <div className="space-y-2">
          <h3 className="text-sm font-medium">Join by Code</h3>
          <input value={joinCode} onChange={(e) => setJoinCode(e.target.value.toUpperCase())} className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm" />
          <button
            type="button"
            disabled={!selectedWalletId || !joinCode}
            onClick={() => joinCompetitionMutation.mutate()}
            className="rounded-lg border border-slate-700 px-3 py-2 text-sm disabled:opacity-50"
          >
            Join
          </button>
          {!selectedWalletId ? <div className="text-xs text-amber-300">Select a wallet to join.</div> : null}
        </div>
      </div>

      {competitionPerfQuery.data ? (
        <div className="rounded-xl border border-slate-800 bg-panel p-4">
          {(competitionPerfQuery.data.series || []).length < 2 ? (
            <div className="mb-3 rounded border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs text-amber-300">
              Competition has fewer than 2 active participants with wallets. Invite/join another user to compare returns.
            </div>
          ) : null}
          <CompetitionChart
            title={`${competitionPerfQuery.data.name} - Return %`}
            series={competitionPerfQuery.data.series.map((s) => ({
              user_id: s.user_id,
              user_label: s.user_label,
              points: s.points.map((p) => ({ date: p.date, return_percent: p.return_percent }))
            }))}
          />
          <div className="mt-3 text-sm">
            <h4 className="mb-2 font-medium">Leaderboard</h4>
            {(competitionPerfQuery.data.leaderboard || []).map((r, idx) => (
              <div key={`${r.user_id}-${idx}`} className="flex justify-between border-b border-slate-900 py-1">
                <span>{idx + 1}. {r.user_label || r.user_id.slice(0, 8)}</span>
                <span>{Number(r.return_percent).toFixed(2)}%</span>
              </div>
            ))}
            {!(competitionPerfQuery.data.leaderboard || []).length ? <div className="text-xs text-muted">No leaderboard entries yet.</div> : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
