// Mirrors BR-14 (backend app/modules/proposals/transitions.py) to offer only valid moves.
// The backend stays the authority and answers 409 invalid_transition for anything else.
const OUTCOMES = ['accepted', 'rejected', 'withdrawn', 'expired']

export const ALLOWED: Record<string, string[]> = {
  draft: ['submitted'],
  submitted: ['viewed', 'interviewing', 'negotiating', ...OUTCOMES],
  viewed: ['interviewing', 'negotiating', ...OUTCOMES],
  interviewing: ['negotiating', ...OUTCOMES],
  negotiating: OUTCOMES,
  expired: ['interviewing', 'negotiating', 'accepted'],
  accepted: [],
  rejected: [],
  withdrawn: [],
}

export const REOPENABLE = ['accepted', 'rejected', 'withdrawn', 'expired']
export const PROPOSAL_STATUSES = Object.keys(ALLOWED)
/** The happy path shown as a stepper; other statuses are shown as an extra badge. */
export const STEPS = ['draft', 'submitted', 'viewed', 'interviewing', 'negotiating', 'accepted']
