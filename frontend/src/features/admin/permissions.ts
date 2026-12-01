import { ROUTE_PERMISSIONS, type AdminPermission } from "./constants/permissions";

// 그 경로를 열 수 있는지
export function canOpen(permissions: readonly AdminPermission[], href: string) {
  const need = ROUTE_PERMISSIONS[href];
  return !need || need.some((p) => permissions.includes(p));
}
