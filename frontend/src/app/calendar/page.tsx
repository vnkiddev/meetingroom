'use client';

import React, { useCallback, useEffect, useState } from 'react';
import dynamic from 'next/dynamic';
import { useRouter } from 'next/navigation';
import {
  LogOut,
  Building2,
  SlidersHorizontal,
  X,
  Shield,
  Monitor,
  Video,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import { BookingModal } from '@/components/BookingModal';
import { BookingDetailModal } from '@/components/BookingDetailModal';
import api from '@/lib/api';
import { clearAuth, getUser, isAdmin } from '@/lib/auth';
import { Room, Location, Booking, FilterState } from '@/types';
import { getLocationColor } from '@/lib/utils';

// Dynamic import to avoid SSR issues with FullCalendar
const FullCalendarWrapper = dynamic(() => import('@/components/FullCalendarWrapper'), {
  ssr: false,
  loading: () => (
    <div className="flex items-center justify-center h-full">
      <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-blue-600" />
    </div>
  ),
});

const DEFAULT_FILTERS: FilterState = {
  location_id: '',
  min_capacity: '',
  has_projector: false,
  has_camera: false,
};

// ── Cookie helpers (per-user, 365-day expiry) ─────────────────────────────────

function filterCookieKey(email: string) {
  // "huett3@tcbs.com.vn" → "mrb_filters_huett3_tcbs_com_vn"
  return 'mrb_filters_' + email.replace(/[@.]/g, '_');
}

function getCookie(name: string): string | null {
  if (typeof document === 'undefined') return null;
  const match = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
  return match ? decodeURIComponent(match[1]) : null;
}

function setCookie(name: string, value: string, days = 365) {
  const expires = new Date(Date.now() + days * 864e5).toUTCString();
  document.cookie = `${name}=${encodeURIComponent(value)}; expires=${expires}; path=/; SameSite=Lax`;
}

function loadSavedFilters(email: string): FilterState {
  try {
    const raw = getCookie(filterCookieKey(email));
    if (raw) return { ...DEFAULT_FILTERS, ...JSON.parse(raw) };
  } catch {}
  return DEFAULT_FILTERS;
}

function saveFilters(email: string, f: FilterState) {
  try { setCookie(filterCookieKey(email), JSON.stringify(f)); } catch {}
}

export default function CalendarPage() {
  const router = useRouter();

  // user/admin loaded client-side to avoid SSR hydration mismatch
  const [user, setUser] = useState<import('@/lib/auth').AuthUser | null>(null);
  const [admin, setAdmin] = useState(false);
  const [authReady, setAuthReady] = useState(false);

  const [rooms, setRooms] = useState<Room[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [loading, setLoading] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(true);

  // Filters — initialized from cookie on first render
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);
  const [pendingFilters, setPendingFilters] = useState<FilterState>(DEFAULT_FILTERS);
  const [filtersLoaded, setFiltersLoaded] = useState(false);

  // Date range for fetching bookings
  const [dateRange, setDateRange] = useState<{ start: string; end: string }>({
    start: new Date().toISOString(),
    end: new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString(),
  });

  // Booking modals
  const [bookingModalOpen, setBookingModalOpen] = useState(false);
  const [selectedRoomId, setSelectedRoomId] = useState<number | undefined>();
  const [selectedStart, setSelectedStart] = useState<Date | undefined>();
  const [selectedEnd, setSelectedEnd] = useState<Date | undefined>();

  const [detailModalOpen, setDetailModalOpen] = useState(false);
  const [selectedBooking, setSelectedBooking] = useState<Booking | null>(null);

  // Load auth from localStorage (client-only) then redirect if not logged in
  useEffect(() => {
    const u = getUser();
    const a = u?.role === 'admin';
    setUser(u);
    setAdmin(a);
    setAuthReady(true);
    if (!u) router.replace('/login');
  }, [router]);

  // Load saved filters from cookie once user is known
  useEffect(() => {
    if (!user) return;
    const saved = loadSavedFilters(user.email);
    setFilters(saved);
    setPendingFilters(saved);
    setFiltersLoaded(true);
  }, [user]);

  // Fetch locations
  useEffect(() => {
    api.get('/locations').then((res) => setLocations(res.data)).catch(console.error);
  }, []);

  // Fetch rooms when filters change (skip until localStorage has been read)
  useEffect(() => {
    if (!filtersLoaded) return;
    const params: Record<string, string> = {};
    if (filters.location_id) params.location_id = filters.location_id;
    if (filters.min_capacity) params.min_capacity = filters.min_capacity;
    if (filters.has_projector) params.has_projector = 'true';
    if (filters.has_camera) params.has_camera = 'true';

    api.get('/rooms', { params }).then((res) => {
      setRooms(res.data);
      setLoading(false);
    }).catch(console.error);
  }, [filters, filtersLoaded]);

  // Fetch bookings when date range or filters change
  const fetchBookings = useCallback(() => {
    const params: Record<string, string> = {
      from_dt: dateRange.start,
      to_dt: dateRange.end,
    };
    if (filters.location_id) params.location_id = filters.location_id;

    api.get('/bookings', { params }).then((res) => {
      setBookings(res.data);
    }).catch(console.error);
  }, [dateRange, filters]);

  useEffect(() => {
    fetchBookings();
  }, [fetchBookings]);

  const handleLogout = () => {
    clearAuth();
    router.replace('/login');
  };

  const handleApplyFilters = () => {
    setFilters({ ...pendingFilters });
    if (user) saveFilters(user.email, pendingFilters);
  };

  const handleResetFilters = () => {
    setPendingFilters(DEFAULT_FILTERS);
    setFilters(DEFAULT_FILTERS);
    if (user) saveFilters(user.email, DEFAULT_FILTERS);
  };

  const handleDateRangeChange = useCallback((start: string, end: string) => {
    setDateRange({ start, end });
  }, []);

  const handleSelectSlot = useCallback((roomId: number | undefined, start: Date, end: Date) => {
    setSelectedRoomId(roomId);
    setSelectedStart(start);
    setSelectedEnd(end);
    setBookingModalOpen(true);
  }, []);

  const handleEventClick = useCallback((bookingId: number) => {
    const booking = bookings.find((b) => b.id === bookingId);
    if (booking) {
      setSelectedBooking(booking);
      setDetailModalOpen(true);
    }
  }, [bookings]);

  const handleBookingSuccess = () => {
    fetchBookings();
  };

  // Show spinner until auth check completes (prevents SSR hydration mismatch)
  if (!authReady) return (
    <div className="flex items-center justify-center h-screen bg-gray-50">
      <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-blue-600" />
    </div>
  );
  if (!user) return null;

  return (
    <div className="flex flex-col h-screen bg-gray-50">
      {/* Navbar */}
      <header className="bg-white border-b border-gray-200 shadow-sm z-30">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <button
              className="p-1.5 rounded-md hover:bg-gray-100 md:hidden"
              onClick={() => setSidebarOpen(!sidebarOpen)}
            >
              <SlidersHorizontal className="h-5 w-5 text-gray-600" />
            </button>
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center">
                <Building2 className="h-5 w-5 text-white" />
              </div>
              <div>
                <h1 className="text-sm font-bold text-gray-900 leading-none">Đặt Phòng Họp</h1>
                <p className="text-xs text-gray-500 leading-none mt-0.5">Nội Bộ</p>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {admin && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => router.push('/admin')}
              >
                <Shield className="h-4 w-4 mr-1" />
                <span className="hidden sm:inline">Quản trị</span>
              </Button>
            )}
            <div className="hidden sm:flex flex-col items-end">
              <span className="text-sm font-medium text-gray-900">{user.full_name}</span>
              <span className="text-xs text-gray-500">{user.email}</span>
            </div>
            <Button variant="ghost" size="sm" onClick={handleLogout}>
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline ml-1">Đăng xuất</span>
            </Button>
          </div>
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        {/* Sidebar */}
        <aside
          className={`
            ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'}
            fixed md:relative md:translate-x-0 z-20
            w-64 h-full bg-white border-r border-gray-200
            flex flex-col transition-transform duration-200 ease-in-out
            shadow-lg md:shadow-none
          `}
        >
          {/* Sidebar Header */}
          <div className="flex items-center justify-between px-4 py-3 border-b border-gray-200">
            <div className="flex items-center gap-2">
              <SlidersHorizontal className="h-4 w-4 text-gray-600" />
              <span className="text-sm font-semibold text-gray-700">Bộ lọc</span>
            </div>
            <button
              className="md:hidden p-1 rounded hover:bg-gray-100"
              onClick={() => setSidebarOpen(false)}
            >
              <X className="h-4 w-4 text-gray-500" />
            </button>
          </div>

          {/* Filter Controls */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {/* Location */}
            <div className="space-y-1.5">
              <Label>Chi nhánh</Label>
              <select
                value={pendingFilters.location_id}
                onChange={(e) => setPendingFilters({ ...pendingFilters, location_id: e.target.value })}
                className="flex h-9 w-full rounded-md border border-gray-300 bg-white px-3 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">Tất cả chi nhánh</option>
                {locations.map((loc) => (
                  <option key={loc.id} value={loc.id}>
                    {loc.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Min Capacity */}
            <div className="space-y-1.5">
              <Label>Sức chứa tối thiểu</Label>
              <Input
                type="number"
                min={1}
                placeholder="VD: 10"
                value={pendingFilters.min_capacity}
                onChange={(e) => setPendingFilters({ ...pendingFilters, min_capacity: e.target.value })}
                className="h-9"
              />
            </div>

            {/* Has Projector */}
            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="has_projector"
                checked={pendingFilters.has_projector}
                onChange={(e) => setPendingFilters({ ...pendingFilters, has_projector: e.target.checked })}
                className="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
              />
              <Label htmlFor="has_projector" className="flex items-center gap-1 cursor-pointer">
                <Monitor className="h-3.5 w-3.5" />
                Có máy chiếu
              </Label>
            </div>

            {/* Has Camera */}
            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="has_camera"
                checked={pendingFilters.has_camera}
                onChange={(e) => setPendingFilters({ ...pendingFilters, has_camera: e.target.checked })}
                className="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
              />
              <Label htmlFor="has_camera" className="flex items-center gap-1 cursor-pointer">
                <Video className="h-3.5 w-3.5" />
                Có camera
              </Label>
            </div>

            {/* Apply Button */}
            <div className="space-y-2 pt-2">
              <Button className="w-full" size="sm" onClick={handleApplyFilters}>
                Áp dụng
              </Button>
              <Button className="w-full" variant="outline" size="sm" onClick={handleResetFilters}>
                Xóa bộ lọc
              </Button>
            </div>

            {/* Room legend */}
            <div className="pt-4 border-t border-gray-200">
              <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">
                Phòng họp ({rooms.length})
              </p>
              <div className="space-y-2">
                {rooms.slice(0, 10).map((room) => (
                  <div key={room.id} className="flex items-center gap-2">
                    <div
                      className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                      style={{ backgroundColor: getLocationColor(room.location?.name) }}
                    />
                    <div className="min-w-0">
                      <p className="text-xs text-gray-700 truncate">{room.name}</p>
                      <p className="text-xs text-gray-400">
                        {room.capacity} người
                        {room.has_projector ? ' • Chiếu' : ''}
                        {room.has_camera ? ' • Cam' : ''}
                      </p>
                    </div>
                  </div>
                ))}
                {rooms.length > 10 && (
                  <p className="text-xs text-gray-400">+{rooms.length - 10} phòng khác</p>
                )}
              </div>
            </div>

            {/* Location color legend */}
            {locations.length > 0 && (
              <div className="pt-4 border-t border-gray-200">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">
                  Màu theo chi nhánh
                </p>
                <div className="space-y-1.5">
                  {locations.map((loc) => (
                    <div key={loc.id} className="flex items-center gap-2">
                      <div
                        className="w-3 h-3 rounded flex-shrink-0"
                        style={{ backgroundColor: getLocationColor(loc.name) }}
                      />
                      <p className="text-xs text-gray-600 truncate">{loc.name}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </aside>

        {/* Overlay for mobile sidebar */}
        {sidebarOpen && (
          <div
            className="fixed inset-0 bg-black/30 z-10 md:hidden"
            onClick={() => setSidebarOpen(false)}
          />
        )}

        {/* Main Calendar Area */}
        <main className="flex-1 overflow-hidden flex flex-col min-w-0">
          {loading ? (
            <div className="flex items-center justify-center flex-1">
              <div className="text-center">
                <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-blue-600 mx-auto mb-3" />
                <p className="text-sm text-gray-500">Đang tải lịch...</p>
              </div>
            </div>
          ) : (
            <div className="flex-1 overflow-hidden p-4">
              <FullCalendarWrapper
                rooms={rooms}
                bookings={bookings}
                onDateRangeChange={handleDateRangeChange}
                onSelectSlot={handleSelectSlot}
                onEventClick={handleEventClick}
              />
            </div>
          )}
        </main>
      </div>

      {/* Booking Modal */}
      <BookingModal
        isOpen={bookingModalOpen}
        onClose={() => setBookingModalOpen(false)}
        onSuccess={handleBookingSuccess}
        rooms={rooms}
        initialRoomId={selectedRoomId}
        initialStart={selectedStart}
        initialEnd={selectedEnd}
        isAdmin={admin}
      />

      {/* Detail Modal */}
      <BookingDetailModal
        isOpen={detailModalOpen}
        onClose={() => setDetailModalOpen(false)}
        onSuccess={handleBookingSuccess}
        booking={selectedBooking}
        rooms={rooms}
      />
    </div>
  );
}
