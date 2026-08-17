import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDateTime(dateStr: string): string {
  const date = new Date(dateStr);
  return date.toLocaleString('vi-VN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatDate(dateStr: string): string {
  const date = new Date(dateStr);
  return date.toLocaleDateString('vi-VN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  });
}

export function toLocalDatetimeValue(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function getLocationColor(locationName?: string): string {
  if (!locationName) return '#3b82f6';
  const name = locationName.toLowerCase();
  if (name.includes('hcm') || name.includes('hồ chí minh') || name.includes('ho chi minh')) {
    return '#3b82f6'; // blue
  }
  if (name.includes('quang trung') || name.includes('quảng trung')) {
    return '#22c55e'; // green
  }
  if (name.includes('trần duy hưng') || name.includes('tran duy hung')) {
    return '#a855f7'; // purple
  }
  // fallback by hash
  const colors = ['#3b82f6', '#22c55e', '#a855f7', '#f59e0b', '#ef4444', '#06b6d4'];
  let hash = 0;
  for (let i = 0; i < locationName.length; i++) {
    hash = (hash + locationName.charCodeAt(i)) % colors.length;
  }
  return colors[hash];
}
