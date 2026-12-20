import {
  Activity, BarChart3, Bot, FileText, Gauge, Globe, LayoutDashboard, Link2, Mail, Network, Search, Settings,
  ShieldAlert, Sparkles, Target, Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
}

export const NAV: NavItem[] = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/websites/", label: "My Websites", icon: Globe },
  { href: "/backlinks/", label: "Backlink Explorer", icon: Link2 },
  { href: "/referring-domains/", label: "Referring Domains", icon: Network },
  { href: "/competitors/", label: "Competitor Intelligence", icon: Users },
  { href: "/backlink-gap/", label: "Backlink Gap", icon: Target },
  { href: "/authority/", label: "Authority Monitor", icon: Gauge },
  { href: "/forensics/", label: "Backlink Forensics", icon: ShieldAlert },
  { href: "/link-quality/", label: "Link Quality", icon: BarChart3 },
  { href: "/opportunities/", label: "Opportunities", icon: Search },
  { href: "/content/", label: "Content Recommendations", icon: Sparkles },
  { href: "/outreach/", label: "Outreach", icon: Mail },
  { href: "/reports/", label: "Reports", icon: FileText },
  { href: "/agents/", label: "Agent Activity", icon: Bot },
  { href: "/settings/", label: "Settings", icon: Settings },
];

export const ActivityIcon = Activity;
