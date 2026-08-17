'use client';

import React, { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ExternalLink, Calendar, Clock, Users, MapPin, FileText, Video, Pencil, Trash2, X, CheckCircle2, RefreshCw } from 'lucide-react';
import { Modal } from '@/components/ui/modal';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import api from '@/lib/api';
import { Booking, Room } from '@/types';
import { formatDateTime, toLocalDatetimeValue } from '@/lib/utils';
import { getUser, isAdmin } from '@/lib/auth';

const editSchema = z.object({
  title: z.string().min(1, 'Vui lòng nhập tiêu đề cuộc họp'),
  room_id: z.coerce.number().min(1, 'Vui lòng chọn phòng họp'),
  start_time: z.string().min(1, 'Vui lòng chọn giờ bắt đầu'),
  end_time: z.string().min(1, 'Vui lòng chọn giờ kết thúc'),
  attendees: z.string().optional(),
  notes: z.string().optional(),
  teams_meeting_url: z.string().url('URL không hợp lệ').optional().or(z.literal('')),
});

type EditFormData = z.infer<typeof editSchema>;

interface BookingDetailModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  booking: Booking | null;
  rooms: Room[];
}

export function BookingDetailModal({
  isOpen,
  onClose,
  onSuccess,
  booking,
  rooms,
}: BookingDetailModalProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [deleteScope, setDeleteScope] = useState<'single' | 'series'>('single');

  const currentUser = getUser();
  const admin = isAdmin();
  const canEdit = booking ? (admin || currentUser?.id === booking.user_id) : false;

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<EditFormData>({
    resolver: zodResolver(editSchema),
  });

  const handleEdit = () => {
    if (!booking) return;
    reset({
      title: booking.title,
      room_id: booking.room_id,
      start_time: toLocalDatetimeValue(new Date(booking.start_time)),
      end_time: toLocalDatetimeValue(new Date(booking.end_time)),
      attendees: booking.attendees || '',
      notes: booking.notes || '',
      teams_meeting_url: booking.teams_meeting_url || '',
    });
    setIsEditing(true);
    setError('');
  };

  const onSubmit = async (data: EditFormData) => {
    if (!booking) return;
    setIsSubmitting(true);
    setError('');
    try {
      await api.patch(`/bookings/${booking.id}`, {
        ...data,
        start_time: new Date(data.start_time).toISOString(),
        end_time: new Date(data.end_time).toISOString(),
        teams_meeting_url: data.teams_meeting_url || undefined,
      });
      setSuccessMessage('Cập nhật lịch thành công!');
      onSuccess();
      setTimeout(() => {
        onClose();
      }, 1500);
    } catch (err: unknown) {
      const e = err as { response?: { status?: number; data?: { detail?: string } } };
      if (e.response?.status === 409) {
        setError('Phòng đã được đặt trong khung giờ này. Vui lòng chọn thời gian khác.');
      } else {
        setError(e.response?.data?.detail || 'Có lỗi xảy ra. Vui lòng thử lại.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async () => {
    if (!booking) return;
    setIsDeleting(true);
    try {
      const url = deleteScope === 'series'
        ? `/bookings/${booking.id}?cancel_series=true`
        : `/bookings/${booking.id}`;
      await api.delete(url);
      setSuccessMessage(
        deleteScope === 'series'
          ? 'Đã huỷ toàn bộ chuỗi lịch thành công.'
          : 'Đã huỷ đặt phòng thành công.',
      );
      onSuccess();
      setTimeout(() => {
        onClose();
      }, 1500);
    } catch (err: unknown) {
      const e = err as { response?: { data?: { detail?: string } } };
      setError(e.response?.data?.detail || 'Không thể huỷ đặt phòng. Vui lòng thử lại.');
      setShowDeleteConfirm(false);
    } finally {
      setIsDeleting(false);
    }
  };

  const handleClose = () => {
    setIsEditing(false);
    setShowDeleteConfirm(false);
    setError('');
    setSuccessMessage('');
    setDeleteScope('single');
    onClose();
  };

  if (!booking) return null;

  return (
    <Modal
      isOpen={isOpen}
      onClose={handleClose}
      title={isEditing ? 'Chỉnh Sửa Đặt Phòng' : 'Chi Tiết Đặt Phòng'}
      size="lg"
    >
      {isEditing ? (
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="space-y-1">
            <Label htmlFor="edit-title">
              Tiêu đề cuộc họp <span className="text-red-500">*</span>
            </Label>
            <Input id="edit-title" {...register('title')} />
            {errors.title && <p className="text-xs text-red-500">{errors.title.message}</p>}
          </div>

          <div className="space-y-1">
            <Label htmlFor="edit-room">
              Phòng họp <span className="text-red-500">*</span>
            </Label>
            <select
              id="edit-room"
              {...register('room_id')}
              className="flex h-10 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
            >
              {rooms.map((room) => (
                <option key={room.id} value={room.id}>
                  {room.name} ({room.capacity} người{room.has_projector ? ', có máy chiếu' : ''})
                  {room.location ? ` - ${room.location.name}` : ''}
                </option>
              ))}
            </select>
            {errors.room_id && <p className="text-xs text-red-500">{errors.room_id.message}</p>}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label htmlFor="edit-start">Giờ bắt đầu <span className="text-red-500">*</span></Label>
              <Input id="edit-start" type="datetime-local" {...register('start_time')} />
              {errors.start_time && <p className="text-xs text-red-500">{errors.start_time.message}</p>}
            </div>
            <div className="space-y-1">
              <Label htmlFor="edit-end">Giờ kết thúc <span className="text-red-500">*</span></Label>
              <Input id="edit-end" type="datetime-local" {...register('end_time')} />
              {errors.end_time && <p className="text-xs text-red-500">{errors.end_time.message}</p>}
            </div>
          </div>

          <div className="space-y-1">
            <Label htmlFor="edit-attendees">Người tham dự</Label>
            <Input id="edit-attendees" {...register('attendees')} placeholder="email1, email2..." />
          </div>

          <div className="space-y-1">
            <Label htmlFor="edit-notes">Ghi chú</Label>
            <textarea
              id="edit-notes"
              rows={3}
              className="flex w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none"
              {...register('notes')}
            />
          </div>

          <div className="space-y-1">
            <Label htmlFor="edit-teams">Link Teams Meeting</Label>
            <Input id="edit-teams" type="url" {...register('teams_meeting_url')} placeholder="https://teams.microsoft.com/..." />
            {errors.teams_meeting_url && <p className="text-xs text-red-500">{errors.teams_meeting_url.message}</p>}
          </div>

          {successMessage && (
            <div className="rounded-md bg-green-50 border border-green-200 px-4 py-3 flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 text-green-500 flex-shrink-0" />
              <p className="text-sm text-green-700 font-medium">{successMessage}</p>
            </div>
          )}

          {error && (
            <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3">
              <p className="text-sm text-red-700">{error}</p>
            </div>
          )}

          <div className="flex justify-end gap-3 pt-2">
            <Button type="button" variant="outline" onClick={() => { setIsEditing(false); setError(''); }}>
              Huỷ
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? 'Đang lưu...' : 'Lưu thay đổi'}
            </Button>
          </div>
        </form>
      ) : showDeleteConfirm ? (
        <div className="space-y-4">
          {successMessage && (
            <div className="rounded-md bg-green-50 border border-green-200 px-4 py-3 flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 text-green-500 flex-shrink-0" />
              <p className="text-sm text-green-700 font-medium">{successMessage}</p>
            </div>
          )}

          <div className="rounded-md bg-red-50 border border-red-200 p-4">
            <p className="text-sm text-red-700 font-medium">
              Bạn có chắc chắn muốn huỷ đặt phòng này không?
            </p>
            <p className="text-sm text-red-600 mt-1">
              &quot;{booking.title}&quot; — {formatDateTime(booking.start_time)}
            </p>
            <p className="text-xs text-red-500 mt-2">Hành động này không thể hoàn tác.</p>
          </div>

          {/* Series cancel options */}
          {(booking.recurrence_rule || booking.parent_booking_id) && (
            <div className="border border-orange-200 bg-orange-50 rounded-lg p-3 space-y-2">
              <p className="text-xs font-semibold text-orange-700 flex items-center gap-1">
                <RefreshCw className="h-3.5 w-3.5" />
                Đây là lịch định kỳ — chọn phạm vi huỷ:
              </p>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="radio"
                  name="delete_scope"
                  checked={deleteScope === 'single'}
                  onChange={() => setDeleteScope('single')}
                  className="text-orange-600"
                />
                <span className="text-sm text-gray-700">Chỉ huỷ lịch này</span>
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="radio"
                  name="delete_scope"
                  checked={deleteScope === 'series'}
                  onChange={() => setDeleteScope('series')}
                  className="text-orange-600"
                />
                <span className="text-sm text-gray-700 font-medium">Huỷ toàn bộ chuỗi lịch</span>
              </label>
            </div>
          )}

          {error && (
            <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3">
              <p className="text-sm text-red-700">{error}</p>
            </div>
          )}
          <div className="flex justify-end gap-3">
            <Button variant="outline" onClick={() => { setShowDeleteConfirm(false); setDeleteScope('single'); }}>
              Không
            </Button>
            <Button variant="destructive" onClick={handleDelete} disabled={isDeleting}>
              {isDeleting
                ? 'Đang huỷ...'
                : deleteScope === 'series'
                ? 'Huỷ toàn bộ chuỗi'
                : 'Xác nhận huỷ'}
            </Button>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Title */}
          <div>
            <h3 className="text-xl font-semibold text-gray-900">{booking.title}</h3>
          </div>

          {/* Details */}
          <div className="space-y-3">
            <div className="flex items-start gap-3">
              <MapPin className="h-4 w-4 text-gray-400 mt-0.5 flex-shrink-0" />
              <div>
                <p className="text-sm font-medium text-gray-900">
                  {booking.room?.name || `Phòng #${booking.room_id}`}
                </p>
                {booking.room?.location && (
                  <p className="text-xs text-gray-500">{booking.room.location.name}</p>
                )}
                <div className="flex gap-2 mt-1">
                  {booking.room?.capacity && (
                    <span className="text-xs text-gray-500">{booking.room.capacity} người</span>
                  )}
                  {booking.room?.has_projector && (
                    <span className="text-xs text-blue-600">• Có máy chiếu</span>
                  )}
                </div>
              </div>
            </div>

            <div className="flex items-center gap-3">
              <Calendar className="h-4 w-4 text-gray-400 flex-shrink-0" />
              <p className="text-sm text-gray-700">{formatDateTime(booking.start_time)}</p>
            </div>

            <div className="flex items-center gap-3">
              <Clock className="h-4 w-4 text-gray-400 flex-shrink-0" />
              <p className="text-sm text-gray-700">
                Đến {formatDateTime(booking.end_time)}
              </p>
            </div>

            {booking.user && (
              <div className="flex items-center gap-3">
                <Users className="h-4 w-4 text-gray-400 flex-shrink-0" />
                <div>
                  <p className="text-sm text-gray-700">
                    Người đặt: <span className="font-medium">{booking.user.full_name}</span>
                  </p>
                  <p className="text-xs text-gray-500">{booking.user.email}</p>
                </div>
              </div>
            )}

            {booking.attendees && (
              <div className="flex items-start gap-3">
                <Users className="h-4 w-4 text-gray-400 mt-0.5 flex-shrink-0" />
                <div>
                  <p className="text-xs text-gray-500 mb-1">Người tham dự:</p>
                  <p className="text-sm text-gray-700">{booking.attendees}</p>
                </div>
              </div>
            )}

            {booking.notes && (
              <div className="flex items-start gap-3">
                <FileText className="h-4 w-4 text-gray-400 mt-0.5 flex-shrink-0" />
                <div>
                  <p className="text-xs text-gray-500 mb-1">Ghi chú:</p>
                  <p className="text-sm text-gray-700 whitespace-pre-wrap">{booking.notes}</p>
                </div>
              </div>
            )}

            {booking.teams_meeting_url && (
              <div className="flex items-center gap-3">
                <Video className="h-4 w-4 text-gray-400 flex-shrink-0" />
                <a
                  href={booking.teams_meeting_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sm text-blue-600 hover:text-blue-800 flex items-center gap-1"
                >
                  Tham gia Teams Meeting
                  <ExternalLink className="h-3 w-3" />
                </a>
              </div>
            )}
          </div>

          {error && (
            <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3">
              <p className="text-sm text-red-700">{error}</p>
            </div>
          )}

          {/* Actions */}
          <div className="flex items-center justify-between pt-2 border-t border-gray-100">
            <Button variant="ghost" onClick={handleClose}>
              <X className="h-4 w-4 mr-1" />
              Đóng
            </Button>
            {canEdit && (
              <div className="flex gap-2">
                <Button variant="outline" onClick={handleEdit}>
                  <Pencil className="h-4 w-4 mr-1" />
                  Sửa
                </Button>
                <Button variant="destructive" onClick={() => setShowDeleteConfirm(true)}>
                  <Trash2 className="h-4 w-4 mr-1" />
                  Huỷ đặt phòng
                </Button>
              </div>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}
