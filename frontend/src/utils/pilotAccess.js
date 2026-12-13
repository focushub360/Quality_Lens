export const isPilotMaster = (user) =>
  user?.role === 'master_admin' || user?.is_master_admin === true;

export const canUsePilot = (user) =>
  user?.is_active !== false && user?.status !== 'inactive' &&
  (isPilotMaster(user) || user?.pilot_inspection_enabled === true);
