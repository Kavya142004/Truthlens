import {
  Activity,
  Bell,
  Brain,
  Images,
  LayoutDashboard,
  ScanFace,
  ScrollText,
  Settings,
  Users,
  type LucideIcon,
} from "lucide-react";

export const roles = ["user", "admin"];

type NavigationItem = {
  to: string;
  label: string;
  icon: LucideIcon;
  roles?: string[];
};

export const navigation: NavigationItem[] = [
  { to: "/app", label: "Dashboard", icon: LayoutDashboard },
  { to: "/app/check", label: "Check a file", icon: ScanFace },
  { to: "/app/analyses", label: "My results", icon: Images },
  { to: "/app/model", label: "How good is it?", icon: Brain },
  { to: "/app/system", label: "System", icon: Activity, roles: ["admin"] },
  { to: "/app/users", label: "Users", icon: Users, roles: ["admin"] },
  { to: "/app/audit", label: "Audit log", icon: ScrollText, roles: ["admin"] },
  { to: "/app/notifications", label: "Notifications", icon: Bell },
  { to: "/app/settings", label: "Settings", icon: Settings },
];
