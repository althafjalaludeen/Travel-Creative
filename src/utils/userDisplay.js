export function getUserDisplayName(user) {
  if (!user) return 'Team Member';
  const fullName = [user.first_name, user.last_name].filter(Boolean).join(' ').trim();
  return fullName || user.username || user.email || 'Team Member';
}

export function getUserInitials(user) {
  if (!user) return 'TC';
  if (user.first_name && user.last_name) {
    return `${user.first_name[0]}${user.last_name[0]}`.toUpperCase();
  }
  const name = getUserDisplayName(user);
  return name.slice(0, 2).toUpperCase();
}

export function getRoleLabel(role) {
  if (role === 'ADMIN') return 'Administrator';
  if (role === 'EMPLOYEE') return 'Employee';
  return role || 'Member';
}
