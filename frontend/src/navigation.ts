import {
  Activity,
  Bell,
  Brain,
  CalendarDays,
  ScrollText,
  Settings,
  Share2,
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
  { to: "/app", label: "Days", icon: CalendarDays },
  { to: "/app/measure", label: "Measure", icon: Activity },
  { to: "/app/sharing", label: "Sharing", icon: Share2 },
  { to: "/app/model", label: "How good is it?", icon: Brain },
  { to: "/app/users", label: "Users", icon: Users, roles: ["admin"] },
  { to: "/app/audit", label: "Audit log", icon: ScrollText, roles: ["admin"] },
  { to: "/app/notifications", label: "Notifications", icon: Bell },
  { to: "/app/settings", label: "Settings", icon: Settings },
];
