import React from 'react'
import ReactDOM from 'react-dom/client'
import CampaignBoardView from './CampaignBoardView'
import '../index.css'

const BASE_PROJECT = {
  brief: '', owner_id: null, supporting_owner_ids: [], priority: '',
  start_date: null, end_date: null, estimated_weekly_hours: null,
  next_step_ai: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
}
const BASE_TASK = {
  parent_task_id: null, description: '', assignee_id: null, priority: '',
  estimated_hours: null, due_date: null, dependency_ids: [],
  completion_criteria: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
}
const isoDaysFromNow = (days: number): string => {
  const d = new Date(Date.now() + days * 86_400_000)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}
const PROJECTS = [
  { ...BASE_PROJECT, id: 'p1', initiative_id: 'i1', title: 'Alpha build', status: 'Active', start_date: isoDaysFromNow(-5), end_date: isoDaysFromNow(25) },
  { ...BASE_PROJECT, id: 'p2', initiative_id: 'i1', title: 'Beta undated', status: 'Ready' },
  { ...BASE_PROJECT, id: 'p5', initiative_id: 'i1', title: 'Gamma push', status: 'Active', start_date: isoDaysFromNow(-2), end_date: isoDaysFromNow(18) },
  { ...BASE_PROJECT, id: 'p6', initiative_id: 'i1', title: 'Harbour light', status: 'Active', start_date: isoDaysFromNow(-9), end_date: isoDaysFromNow(40) },
  { ...BASE_PROJECT, id: 'p7', initiative_id: 'i1', title: 'Winter store', status: 'Active', start_date: isoDaysFromNow(-1), end_date: isoDaysFromNow(12) },
  { ...BASE_PROJECT, id: 'p8', initiative_id: 'i1', title: 'Ember watch', status: 'Active', start_date: isoDaysFromNow(-4), end_date: isoDaysFromNow(29) },
  { ...BASE_PROJECT, id: 'p4', initiative_id: 'i2', title: 'Delta quiet', status: 'Ready' },
  { ...BASE_PROJECT, id: 'p9', initiative_id: 'i3', title: 'North field', status: 'Active', start_date: isoDaysFromNow(-3), end_date: isoDaysFromNow(21) },
  { ...BASE_PROJECT, id: 'p10', initiative_id: 'i4', title: 'South field', status: 'Active', start_date: isoDaysFromNow(-6), end_date: isoDaysFromNow(15) },
  { ...BASE_PROJECT, id: 'p11', initiative_id: 'i5', title: 'East field', status: 'Active', start_date: isoDaysFromNow(-7), end_date: isoDaysFromNow(33) },
]
const TASKS = [
  { ...BASE_TASK, id: 'x1', project_id: 'p1', title: 'The big push', status: 'Todo', estimated_hours: 24, due_date: isoDaysFromNow(10) },
  { ...BASE_TASK, id: 'x2', project_id: 'p1', title: 'Branch work', status: 'Todo' },
  { ...BASE_TASK, id: 'x3', project_id: 'p1', title: 'Branch one', status: 'Todo', parent_task_id: 'x2', due_date: isoDaysFromNow(1) },
  { ...BASE_TASK, id: 'x6', project_id: 'p1', title: 'Stuck step', status: 'Blocked' },
]
const data: Record<string, unknown> = {
  '/vision-execution/ideas': [],
  '/vision-execution/initiatives': [
    { id: 'i1', title: 'Spring line' },
    { id: 'i2', title: 'Quiet ground' },
    { id: 'i3', title: 'North reach' },
    { id: 'i4', title: 'South reach' },
    { id: 'i5', title: 'East reach' },
  ],
  '/vision-execution/projects': PROJECTS,
  '/vision-execution/tasks': TASKS,
  '/vision-execution/persons': [],
  '/vision-execution/assets': [],
  '/vision-execution/signals?status_not=resolved,dismissed': [],
  '/vision-execution/capacity-profiles': [],
  '/vision-execution/decisions?entity_type=project&limit=500': [],
  '/vision-execution/temporal/standing': {
    fold_seq: 0, allocation_series_version: 0, projects: {}, allocations: {}, persons: {},
  },
}

window.fetch = (async (url: string) => ({
  ok: true,
  status: 200,
  json: async () => data[url] ?? [],
  text: async () => '',
})) as typeof fetch

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <div className="flex h-dvh flex-col bg-stone-950 text-stone-100">
      <CampaignBoardView />
    </div>
  </React.StrictMode>,
)
