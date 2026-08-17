'use client';

import React, { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import {
  ArrowLeft,
  Building2,
  Calendar,
  ChevronLeft,
  ChevronRight,
  LogOut,
  Pencil,
  RepeatIcon,
  Shield,
  Trash2,
  Search,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Modal } from '@/components/ui/modal';
import { Badge } from '@/components/ui/badge';
import api from '@/lib/api';
import { clearAuth, getUser, isAdmin } from '@/lib/auth';
import { Booking, Room, Location } from '@/types';
import { formatDateTime, toLocalDatetimeValue } from '@/lib/utils';

// ============ SCHEMAS ============
const recurringSchema = z.object({
  title: z.string().min(1, 'Vui lòng nhập tiêu đề cuộc họp'),
  room_id: z.coerce.number().min(1, 'Vui lòng chọn phòng họp'),
  start_time: z.string().min(1, 'Vui lòng chọn giờ bắt đầu'),
  end_time: z.string().min(1, 'Vui lòng chọn giờ kết thúc'),
  attendees: z.string().optional(),
  notes: z.string().optional(),
  teams_meeting_url: z.string().url('URL không hợp lệ').optional().or(z.literal('')),
  rrule_preset: z.string().optional(),
  recurrence_rule: z.string().min(1, 'Vui lòng nhập quy tắc lặp lại'),
});
type RecurringFormData = z.infer<typeof recurringSchema>;

const editSchema = z.object({
  title: z.string().min(1, 'Vui lòng nhập tiêu đề'),
  room_id: z.coerce.number().min(1, 'Vui lòng chọn phòng họp'),
  start_time: z.string().min(1, 'Vui lòng chọn giờ bắt đầu'),
  end_time: z.string().min(1, 'Vui lòng chọn giờ kết thúc'),
  attendees: z.string().optional(),
  notes: z.string().optional(),
  teams_meeting_url: z.string().url('URL không hợp lệ').optional().or(z.literal('')),
});
type EditFormData = z.infer<typeof editSchema>;

// ============ HELPERS ============
const RRULE_PRESETS = [
  { label: 'Hàng tuần (Thứ 2-6, 12 lần)', value: 'FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;COUNT=12' },
  { label: 'Hàng tuần (cùng ngày, 12 lần)', value: 'FREQ=WEEKLY;COUNT=12' },
  { label: 'Hàng ngày (30 ngày)', value: 'FREQ=DAILY;COUNT=30' },
  { label: 'Hàng tháng (6 tháng)', value: 'FREQ=MONTHLY;COUNT=6' },
  { label: 'Tùy chỉnh RRULE', value: 'custom' },
];

function estimateOccurrences(rrule: string): number | null {
  const countMatch = rrule.match(/COUNT=(\d+)/i);
  if (countMatch) return parseInt(countMatch[1]);
  const untilMatch = rrule.match(/UNTIL=(\d{8})/i);
  if (untilMatch) {
    const until = new Date(untilMatch[1].replace(/(\d{4})(\d{2})(\d{2})/, '$1-$2-$3'));
    const freqMatch = rrule.match(/FREQ=(\w+)/i);
    const freq = freqMatch?.[1]?.toUpperCase();
    const now = new Date();
    const diffMs = until.getTime() - now.getTime();
    if (freq === 'DAILY') return Math.ceil(diffMs / (1000 * 60 * 60 * 24));
    if (freq === 'WEEKLY') return Math.ceil(diffMs / (1000 * 60 * 60 * 24 * 7));
    if (freq === 'MONTHLY') return Math.ceil(diffMs / (1000 * 60 * 60 * 24 * 30));
  }
  return null;
}

const PAGE_SIZE = 20;

// ============ MAIN ============
export default function AdminPage() {
  const router = useRouter();
  const user = getUser();
  const admin = isAdmin();

  const [rooms, setRooms] = useState<Room[]>([]);
  const [locations, setLocations] = useState<Location[]>([]);
  const [allBookings, setAllBookings] = useState<Booking[]>([]);
  const [loadingBookings, setLoadingBookings] = useState(true);
  const [page, setPage] = useState(1);

  // Booking table filters
  const [searchUser, setSearchUser] = useState('');
  const [filterRoom, setFilterRoom] = useState('');
  const [filterFromDate, setFilterFromDate] = useState('');
  const [filterToDate, setFilterToDate] = useState('');

  // Edit modal
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [editingBooking, setEditingBooking] = useState<Booking | null>(null);
  const [editError, setEditError] = useState('');
  const [isEditSubmitting, setIsEditSubmitting] = useState(false);

  // Delete confirm
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [deletingBooking, setDeletingBooking] = useState<Booking | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState('');

  // Recurring form feedback
  const [recurringSuccess, setRecurringSuccess] = useState('');
  const [recurringError, setRecurringError] = useState('');
  const [isRecurringSubmitting, setIsRecurringSubmitting] = useState(false);
  const [customRrule, setCustomRrule] = useState(false);

  // Redirect if not authorized
  useEffect(() => {
    if (!user) { router.replace('/login'); return; }
    if (!admin) { router.replace('/calendar'); }
  }, [user, admin, router]);

  // Load static data
  useEffect(() => {
    api.get('/rooms').then((res) => setRooms(res.data)).catch(console.error);
    api.get('/locations').then((res) => setLocations(res.data)).catch(console.error);
  }, []);

  const fetchAdminBookings = useCallback(() => {
    setLoadingBookings(true);
    api.get('/admin/bookings')
      .then((res) => { setAllBookings(res.data); setLoadingBookings(false); })
      .catch(() => setLoadingBookings(false));
  }, []);

  useEffect(() => { fetchAdminBookings(); }, [fetchAdminBookings]);

  // ── Recurring Form ──
  const {
    register: rReg,
    handleSubmit: rSubmit,
    watch: rWatch,
    setValue: rSet,
    reset: rReset,
    formState: { errors: rErrors },
  } = useForm<RecurringFormData>({
    resolver: zodResolver(recurringSchema),
    defaultValues: { recurrence_rule: '', rrule_preset: '' },
  });

  const currentRrule = rWatch('recurrence_rule');
  const occurrenceEstimate = currentRrule ? estimateOccurrences(currentRrule) : null;

  const onRecurringSubmit = async (data: RecurringFormData) => {
    setIsRecurringSubmitting(true);
    setRecurringError('');
    setRecurringSuccess('');
    try {
      await api.post('/bookings', {
        room_id: data.room_id,
        title: data.title,
        start_time: new Date(data.start_time).toISOString(),
        end_time: new Date(data.end_time).toISOString(),
        attendees: data.attendees || undefined,
        notes: data.notes || undefined,
        teams_meeting_url: data.teams_meeting_url || undefined,
        recurrence_rule: data.recurrence_rule,
      });
      setRecurringSuccess('Đã tạo lịch họp định kỳ thành công!');
      rReset({ recurrence_rule: '', rrule_preset: '' });
      setCustomRrule(false);
      fetchAdminBookings();
    } catch (err: unknown) {
      const e = err as { response?: { status?: number; data?: { detail?: string } } };
      if (e.response?.status === 409) {
        setRecurringError('Có xung đột lịch họp. Vui lòng kiểm tra lại thời gian.');
      } else {
        setRecurringError(e.response?.data?.detail || 'Có lỗi xảy ra. Vui lòng thử lại.');
      }
    } finally {
      setIsRecurringSubmitting(false);
    }
  };

  // ── Edit Form ──
  const {
    register: eReg,
    handleSubmit: eSubmit,
    reset: eReset,
    formState: { errors: eErrors },
  } = useForm<EditFormData>({ resolver: zodResolver(editSchema) });

  const openEditModal = (booking: Booking) => {
    setEditingBooking(booking);
    setEditError('');
    eReset({
      title: booking.title,
      room_id: booking.room_id,
      start_time: toLocalDatetimeValue(new Date(booking.start_time)),
      end_time: toLocalDatetimeValue(new Date(booking.end_time)),
      attendees: booking.attendees || '',
      notes: booking.notes || '',
      teams_meeting_url: booking.teams_meeting_url || '',
    });
    setEditModalOpen(true);
  };

  const onEditSubmit = async (data: EditFormData) => {
    if (!editingBooking) return;
    setIsEditSubmitting(true);
    setEditError('');
    try {
      await api.patch(`/bookings/${editingBooking.id}`, {
        ...data,
        start_time: new Date(data.start_time).toISOString(),
        end_time: new Date(data.end_time).toISOString(),
        teams_meeting_url: data.teams_meeting_url || undefined,
      });
      setEditModalOpen(false);
      fetchAdminBookings();
    } catch (err: unknown) {
      const e = err as { response?: { status?: number; data?: { detail?: string } } };
      if (e.response?.status === 409) {
        setEditError('Phòng đã được đặt trong khung giờ này.');
      } else {
        setEditError(e.response?.data?.detail || 'Có lỗi xảy ra. Vui lòng thử lại.');
      }
    } finally {
      setIsEditSubmitting(false);
    }
  };

  // ── Delete ──
  const openDeleteModal = (booking: Booking) => {
    setDeletingBooking(booking);
    setDeleteError('');
    setDeleteModalOpen(true);
  };

  const handleDelete = async () => {
    if (!deletingBooking) return;
    setIsDeleting(true);
    try {
      await api.delete(`/bookings/${deletingBooking.id}`);
      setDeleteModalOpen(false);
      fetchAdminBookings();
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } };
      setDeleteError(e.response?.data?.detail || 'Không thể huỷ. Vui lòng thử lại.');
    } finally {
      setIsDeleting(false);
    }
  };

  // ── Filter ──
  const filteredBookings = allBookings.filter((b) => {
    if (
      searchUser &&
      !b.user?.email?.toLowerCase().includes(searchUser.toLowerCase()) &&
      !b.user?.full_name?.toLowerCase().includes(searchUser.toLowerCase()) &&
      !b.title.toLowerCase().includes(searchUser.toLowerCase())
    ) return false;
    if (filterRoom && String(b.room_id) !== filterRoom) return false;
    if (filterFromDate && new Date(b.start_time) < new Date(filterFromDate)) return false;
    if (filterToDate && new Date(b.start_time) > new Date(filterToDate + 'T23:59:59')) return false;
    return true;
  });

  const totalPages = Math.ceil(filteredBookings.length / PAGE_SIZE);
  const paginatedBookings = filteredBookings.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  if (!user || !admin) return null;

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Navbar */}
      <header className="bg-white border-b border-gray-200 shadow-sm sticky top-0 z-20">
        <div className="max-w-7xl mx-auto flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center">
              <Building2 className="h-5 w-5 text-white" />
            </div>
            <div>
              <h1 className="text-sm font-bold text-gray-900">Quản Trị Hệ Thống</h1>
              <p className="text-xs text-gray-500">Đặt Phòng Họp Nội Bộ</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <Button variant="outline" size="sm" onClick={() => router.push('/calendar')}>
              <ArrowLeft className="h-4 w-4 mr-1" />
              Về Lịch
            </Button>
            <div className="hidden sm:flex flex-col items-end">
              <span className="text-sm font-medium text-gray-900">{user.full_name}</span>
              <span className="text-xs text-blue-600 flex items-center gap-1">
                <Shield className="h-3 w-3" /> Admin
              </span>
            </div>
            <Button variant="ghost" size="sm" onClick={() => { clearAuth(); router.replace('/login'); }}>
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 py-8 space-y-10">

        {/* ── Section 1: Recurring Booking ── */}
        <section className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-blue-50 to-indigo-50">
            <div className="flex items-center gap-2">
              <RepeatIcon className="h-5 w-5 text-blue-600" />
              <h2 className="text-lg font-semibold text-gray-900">Tạo Lịch Họp Định Kỳ</h2>
            </div>
            <p className="text-sm text-gray-500 mt-1">Tạo lịch họp lặp lại theo quy tắc RRULE</p>
          </div>

          <form onSubmit={rSubmit(onRecurringSubmit)} className="p-6 space-y-5">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              {/* Title */}
              <div className="space-y-1 md:col-span-2">
                <Label>Tiêu đề cuộc họp <span className="text-red-500">*</span></Label>
                <Input placeholder="VD: Họp team tuần Engineering" {...rReg('title')} />
                {rErrors.title && <p className="text-xs text-red-500">{rErrors.title.message}</p>}
              </div>

              {/* Room */}
              <div className="space-y-1">
                <Label>Phòng họp <span className="text-red-500">*</span></Label>
                <select
                  {...rReg('room_id')}
                  className="flex h-10 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  <option value={0}>-- Chọn phòng họp --</option>
                  {rooms.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name} ({r.capacity} người{r.has_projector ? ', máy chiếu' : ''})
                      {r.location ? ` - ${r.location.name}` : ''}
                    </option>
                  ))}
                </select>
                {rErrors.room_id && <p className="text-xs text-red-500">{rErrors.room_id.message}</p>}
              </div>

              {/* RRULE Preset */}
              <div className="space-y-1">
                <Label>Loại lặp lại <span className="text-red-500">*</span></Label>
                <select
                  {...rReg('rrule_preset')}
                  className="flex h-10 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  onChange={(e) => {
                    const val = e.target.value;
                    rReg('rrule_preset').onChange(e);
                    if (val === 'custom') {
                      setCustomRrule(true);
                      rSet('recurrence_rule', '');
                    } else {
                      setCustomRrule(false);
                      rSet('recurrence_rule', val);
                    }
                  }}
                >
                  <option value="">-- Chọn loại lặp lại --</option>
                  {RRULE_PRESETS.map((p) => (
                    <option key={p.value} value={p.value}>{p.label}</option>
                  ))}
                </select>
              </div>

              {/* Start time */}
              <div className="space-y-1">
                <Label>Giờ bắt đầu <span className="text-red-500">*</span></Label>
                <Input type="datetime-local" {...rReg('start_time')} />
                {rErrors.start_time && <p className="text-xs text-red-500">{rErrors.start_time.message}</p>}
              </div>

              {/* End time */}
              <div className="space-y-1">
                <Label>Giờ kết thúc <span className="text-red-500">*</span></Label>
                <Input type="datetime-local" {...rReg('end_time')} />
                {rErrors.end_time && <p className="text-xs text-red-500">{rErrors.end_time.message}</p>}
              </div>

              {/* RRULE input */}
              <div className="space-y-1 md:col-span-2">
                <Label>RRULE <span className="text-red-500">*</span></Label>
                <Input
                  placeholder="FREQ=WEEKLY;BYDAY=MO;COUNT=12"
                  {...rReg('recurrence_rule')}
                  readOnly={!customRrule}
                  className={!customRrule ? 'bg-gray-50 font-mono text-sm' : 'font-mono text-sm'}
                />
                {rErrors.recurrence_rule && (
                  <p className="text-xs text-red-500">{rErrors.recurrence_rule.message}</p>
                )}
                {currentRrule && occurrenceEstimate !== null && (
                  <p className="text-xs text-blue-600 font-medium">
                    Dự kiến tạo khoảng <strong>{occurrenceEstimate}</strong> buổi họp
                  </p>
                )}
                <p className="text-xs text-gray-400">
                  Ví dụ: FREQ=WEEKLY;BYDAY=MO,WE,FR;COUNT=10 (Thứ 2,4,6 mỗi tuần, 10 lần)
                </p>
              </div>

              {/* Attendees */}
              <div className="space-y-1">
                <Label>Người tham dự</Label>
                <Input placeholder="email1@company.com, email2@company.com" {...rReg('attendees')} />
              </div>

              {/* Teams URL */}
              <div className="space-y-1">
                <Label>Link Teams Meeting</Label>
                <Input type="url" placeholder="https://teams.microsoft.com/..." {...rReg('teams_meeting_url')} />
                {rErrors.teams_meeting_url && <p className="text-xs text-red-500">{rErrors.teams_meeting_url.message}</p>}
              </div>

              {/* Notes */}
              <div className="space-y-1 md:col-span-2">
                <Label>Ghi chú</Label>
                <textarea
                  rows={3}
                  className="flex w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
                  {...rReg('notes')}
                />
              </div>
            </div>

            {recurringError && (
              <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3">
                <p className="text-sm text-red-700">{recurringError}</p>
              </div>
            )}
            {recurringSuccess && (
              <div className="rounded-md bg-green-50 border border-green-200 px-4 py-3">
                <p className="text-sm text-green-700">{recurringSuccess}</p>
              </div>
            )}

            <div className="flex justify-end">
              <Button type="submit" disabled={isRecurringSubmitting}>
                <RepeatIcon className="h-4 w-4 mr-2" />
                {isRecurringSubmitting ? 'Đang tạo...' : 'Tạo lịch định kỳ'}
              </Button>
            </div>
          </form>
        </section>

        {/* ── Section 2: All Bookings ── */}
        <section className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
          <div className="px-6 py-4 border-b border-gray-200 bg-gradient-to-r from-gray-50 to-slate-50">
            <div className="flex items-center gap-2">
              <Calendar className="h-5 w-5 text-gray-600" />
              <h2 className="text-lg font-semibold text-gray-900">Tất Cả Đặt Phòng</h2>
              <Badge variant="info">{filteredBookings.length}</Badge>
            </div>
          </div>

          {/* Filters */}
          <div className="px-6 py-4 border-b border-gray-100 bg-gray-50">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400" />
                <Input
                  placeholder="Tìm tiêu đề/tên/email..."
                  value={searchUser}
                  onChange={(e) => { setSearchUser(e.target.value); setPage(1); }}
                  className="pl-9"
                />
              </div>
              <select
                value={filterRoom}
                onChange={(e) => { setFilterRoom(e.target.value); setPage(1); }}
                className="flex h-10 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">Tất cả phòng</option>
                {rooms.map((r) => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </select>
              <Input
                type="date"
                value={filterFromDate}
                onChange={(e) => { setFilterFromDate(e.target.value); setPage(1); }}
                placeholder="Từ ngày"
              />
              <Input
                type="date"
                value={filterToDate}
                onChange={(e) => { setFilterToDate(e.target.value); setPage(1); }}
                placeholder="Đến ngày"
              />
            </div>
          </div>

          {/* Table */}
          <div className="overflow-x-auto">
            {loadingBookings ? (
              <div className="flex items-center justify-center py-16">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600" />
              </div>
            ) : paginatedBookings.length === 0 ? (
              <div className="text-center py-16 text-gray-500">
                <Calendar className="h-12 w-12 mx-auto mb-3 text-gray-300" />
                <p>Không có đặt phòng nào</p>
              </div>
            ) : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-200 bg-gray-50">
                    <th className="text-left px-4 py-3 font-semibold text-gray-600 w-12">ID</th>
                    <th className="text-left px-4 py-3 font-semibold text-gray-600">Tiêu đề</th>
                    <th className="text-left px-4 py-3 font-semibold text-gray-600">Phòng</th>
                    <th className="text-left px-4 py-3 font-semibold text-gray-600">Người đặt</th>
                    <th className="text-left px-4 py-3 font-semibold text-gray-600">Thời gian</th>
                    <th className="text-left px-4 py-3 font-semibold text-gray-600">Loại</th>
                    <th className="text-right px-4 py-3 font-semibold text-gray-600">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {paginatedBookings.map((booking) => (
                    <tr key={booking.id} className="hover:bg-gray-50 transition-colors">
                      <td className="px-4 py-3 text-gray-400 text-xs">#{booking.id}</td>
                      <td className="px-4 py-3">
                        <p className="font-medium text-gray-900 truncate max-w-[160px]">{booking.title}</p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="text-gray-700">{booking.room?.name || `Phòng #${booking.room_id}`}</p>
                        {booking.room?.location && (
                          <p className="text-xs text-gray-400">{booking.room.location.name}</p>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <p className="text-gray-700">{booking.user?.full_name || '—'}</p>
                        <p className="text-xs text-gray-400">{booking.user?.email}</p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="text-gray-700 whitespace-nowrap text-xs">{formatDateTime(booking.start_time)}</p>
                        <p className="text-xs text-gray-400 whitespace-nowrap">→ {formatDateTime(booking.end_time)}</p>
                      </td>
                      <td className="px-4 py-3">
                        {booking.recurrence_rule ? (
                          <Badge variant="info">Định kỳ</Badge>
                        ) : booking.parent_booking_id ? (
                          <Badge variant="warning">Lặp</Badge>
                        ) : (
                          <Badge variant="default">Một lần</Badge>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-end gap-1">
                          <Button variant="ghost" size="sm" onClick={() => openEditModal(booking)}>
                            <Pencil className="h-4 w-4" />
                          </Button>
                          <Button variant="ghost" size="sm" onClick={() => openDeleteModal(booking)}>
                            <Trash2 className="h-4 w-4 text-red-500" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between px-6 py-4 border-t border-gray-200">
              <p className="text-sm text-gray-500">
                Trang {page}/{totalPages} ({filteredBookings.length} kết quả)
              </p>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page === 1}
                >
                  <ChevronLeft className="h-4 w-4" />
                </Button>
                {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                  let pageNum: number;
                  if (totalPages <= 5) pageNum = i + 1;
                  else if (page <= 3) pageNum = i + 1;
                  else if (page >= totalPages - 2) pageNum = totalPages - 4 + i;
                  else pageNum = page - 2 + i;
                  return (
                    <Button
                      key={pageNum}
                      variant={page === pageNum ? 'default' : 'outline'}
                      size="sm"
                      onClick={() => setPage(pageNum)}
                      className="w-8 h-8 p-0 text-xs"
                    >
                      {pageNum}
                    </Button>
                  );
                })}
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page === totalPages}
                >
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          )}
        </section>
      </div>

      {/* Edit Modal */}
      <Modal isOpen={editModalOpen} onClose={() => setEditModalOpen(false)} title="Sửa Đặt Phòng" size="lg">
        <form onSubmit={eSubmit(onEditSubmit)} className="space-y-4">
          <div className="space-y-1">
            <Label>Tiêu đề <span className="text-red-500">*</span></Label>
            <Input {...eReg('title')} />
            {eErrors.title && <p className="text-xs text-red-500">{eErrors.title.message}</p>}
          </div>
          <div className="space-y-1">
            <Label>Phòng họp <span className="text-red-500">*</span></Label>
            <select
              {...eReg('room_id')}
              className="flex h-10 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              {rooms.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name} ({r.capacity} người{r.has_projector ? ', máy chiếu' : ''})
                </option>
              ))}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label>Giờ bắt đầu <span className="text-red-500">*</span></Label>
              <Input type="datetime-local" {...eReg('start_time')} />
            </div>
            <div className="space-y-1">
              <Label>Giờ kết thúc <span className="text-red-500">*</span></Label>
              <Input type="datetime-local" {...eReg('end_time')} />
            </div>
          </div>
          <div className="space-y-1">
            <Label>Người tham dự</Label>
            <Input {...eReg('attendees')} placeholder="email1, email2..." />
          </div>
          <div className="space-y-1">
            <Label>Ghi chú</Label>
            <textarea
              rows={3}
              className="flex w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
              {...eReg('notes')}
            />
          </div>
          <div className="space-y-1">
            <Label>Link Teams</Label>
            <Input type="url" {...eReg('teams_meeting_url')} placeholder="https://teams.microsoft.com/..." />
            {eErrors.teams_meeting_url && <p className="text-xs text-red-500">{eErrors.teams_meeting_url.message}</p>}
          </div>
          {editError && (
            <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3">
              <p className="text-sm text-red-700">{editError}</p>
            </div>
          )}
          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => setEditModalOpen(false)}>Huỷ</Button>
            <Button type="submit" disabled={isEditSubmitting}>
              {isEditSubmitting ? 'Đang lưu...' : 'Lưu thay đổi'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Delete Confirm Modal */}
      <Modal isOpen={deleteModalOpen} onClose={() => setDeleteModalOpen(false)} title="Xác Nhận Huỷ Đặt Phòng" size="sm">
        <div className="space-y-4">
          <div className="rounded-md bg-red-50 border border-red-200 p-4">
            <p className="text-sm text-red-700 font-medium">Bạn có chắc chắn muốn huỷ đặt phòng này?</p>
            {deletingBooking && (
              <>
                <p className="text-sm text-red-600 mt-1">&quot;{deletingBooking.title}&quot;</p>
                <p className="text-xs text-red-500 mt-1">{formatDateTime(deletingBooking.start_time)}</p>
              </>
            )}
            <p className="text-xs text-red-400 mt-2">Hành động này không thể hoàn tác.</p>
          </div>
          {deleteError && (
            <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3">
              <p className="text-sm text-red-700">{deleteError}</p>
            </div>
          )}
          <div className="flex justify-end gap-3">
            <Button variant="outline" onClick={() => setDeleteModalOpen(false)}>Không</Button>
            <Button variant="destructive" onClick={handleDelete} disabled={isDeleting}>
              {isDeleting ? 'Đang huỷ...' : 'Xác nhận huỷ'}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
