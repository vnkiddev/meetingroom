'use client';

import React, { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Monitor, Info, CheckCircle2, RefreshCw } from 'lucide-react';
import { Modal } from '@/components/ui/modal';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import api from '@/lib/api';
import { Room, BookingCreate } from '@/types';
import { toLocalDatetimeValue } from '@/lib/utils';

const schema = z.object({
  title: z.string().min(1, 'Vui lòng nhập tiêu đề cuộc họp'),
  room_id: z.coerce.number().min(1, 'Vui lòng chọn phòng họp'),
  start_time: z.string().min(1, 'Vui lòng chọn giờ bắt đầu'),
  end_time: z.string().min(1, 'Vui lòng chọn giờ kết thúc'),
  attendees: z.string().optional(),
  notes: z.string().optional(),
  teams_meeting_url: z.string().url('URL không hợp lệ').optional().or(z.literal('')),
  auto_teams: z.boolean().optional(),
});

type FormData = z.infer<typeof schema>;

interface BookingModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  rooms: Room[];
  initialRoomId?: number;
  initialStart?: Date;
  initialEnd?: Date;
  isAdmin?: boolean;
}

const enableAutoTeams = process.env.NEXT_PUBLIC_ENABLE_AUTO_TEAMS_MEETING === 'true';

// ── RRULE helpers ─────────────────────────────────────────────────────────────

const WEEKDAYS = [
  { key: 'MO', label: 'T2' },
  { key: 'TU', label: 'T3' },
  { key: 'WE', label: 'T4' },
  { key: 'TH', label: 'T5' },
  { key: 'FR', label: 'T6' },
  { key: 'SA', label: 'T7' },
  { key: 'SU', label: 'CN' },
];

// Map JS getDay() (0=Sun) → RRULE BYDAY key
const JS_DAY_TO_RRULE = ['SU', 'MO', 'TU', 'WE', 'TH', 'FR', 'SA'];

// Max occurrences per frequency to stay within 1 quarter
const MAX_COUNT: Record<string, number> = { WEEKLY: 13, MONTHLY: 3 };

function buildRRule(
  freq: string,
  days: string[],
  endType: 'count' | 'until',
  count: number,
  until: string,
): string {
  let rule = `RRULE:FREQ=${freq}`;
  if (freq === 'WEEKLY' && days.length > 0) rule += `;BYDAY=${days.join(',')}`;
  if (endType === 'count') {
    rule += `;COUNT=${count}`;
  } else if (until) {
    // UNTIL format: YYYYMMDDTHHMMSSZ
    rule += `;UNTIL=${until.replace(/-/g, '')}T235959Z`;
  }
  return rule;
}

// ── Component ─────────────────────────────────────────────────────────────────

export function BookingModal({
  isOpen,
  onClose,
  onSuccess,
  rooms,
  initialRoomId,
  initialStart,
  initialEnd,
  isAdmin = false,
}: BookingModalProps) {
  const [submitError, setSubmitError] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [successMessage, setSuccessMessage] = useState('');

  // Recurring state (admin only)
  const [isRecurring, setIsRecurring] = useState(false);
  const [rruleFreq, setRruleFreq] = useState('WEEKLY');
  const [rruleDays, setRruleDays] = useState<string[]>(['MO', 'TU', 'WE', 'TH', 'FR']);
  const [rruleEndType, setRruleEndType] = useState<'count' | 'until'>('count');
  const [rruleCount, setRruleCount] = useState(10);
  const [rruleUntil, setRruleUntil] = useState('');

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<FormData>({
    resolver: zodResolver(schema),
  });

  useEffect(() => {
    if (isOpen) {
      setSubmitError('');
      setSuccessMessage('');
      setIsRecurring(false);
      setRruleFreq('WEEKLY');
      setRruleEndType('count');
      setRruleCount(10);
      setRruleUntil('');
      const now = new Date();
      const defaultStart = initialStart || now;
      const defaultEnd = initialEnd || new Date(now.getTime() + 60 * 60 * 1000);
      // Pre-select only the weekday of the chosen start date
      setRruleDays([JS_DAY_TO_RRULE[defaultStart.getDay()]]);
      reset({
        title: '',
        room_id: initialRoomId || 0,
        start_time: toLocalDatetimeValue(defaultStart),
        end_time: toLocalDatetimeValue(defaultEnd),
        attendees: '',
        notes: '',
        teams_meeting_url: '',
        auto_teams: false,
      });
    }
  }, [isOpen, initialRoomId, initialStart, initialEnd, reset]);

  // Reset count to a sane default when frequency changes
  useEffect(() => {
    setRruleCount(rruleFreq === 'MONTHLY' ? 3 : 10);
  }, [rruleFreq]);

  const toggleDay = (day: string) => {
    setRruleDays((prev) =>
      prev.includes(day) ? prev.filter((d) => d !== day) : [...prev, day],
    );
  };

  const onSubmit = async (data: FormData) => {
    if (isRecurring) {
      if (rruleFreq === 'WEEKLY' && rruleDays.length === 0) {
        setSubmitError('Vui lòng chọn ít nhất một ngày trong tuần.');
        return;
      }
      const maxCount = MAX_COUNT[rruleFreq] ?? 13;
      if (rruleEndType === 'count' && rruleCount > maxCount) {
        setSubmitError(`Lịch định kỳ tối đa ${maxCount} lần (1 quý).`);
        return;
      }
      if (rruleEndType === 'until') {
        if (!rruleUntil) {
          setSubmitError('Vui lòng chọn ngày kết thúc.');
          return;
        }
        const startDate = new Date(data.start_time);
        const limitDate = new Date(startDate);
        limitDate.setMonth(limitDate.getMonth() + 3);
        if (new Date(rruleUntil) > limitDate) {
          setSubmitError('Lịch định kỳ tối đa 1 quý (3 tháng) kể từ ngày bắt đầu.');
          return;
        }
      }
    }

    setIsSubmitting(true);
    setSubmitError('');
    try {
      const payload: BookingCreate = {
        room_id: data.room_id,
        title: data.title,
        start_time: new Date(data.start_time).toISOString(),
        end_time: new Date(data.end_time).toISOString(),
        attendees: data.attendees || undefined,
        notes: data.notes || undefined,
        teams_meeting_url: data.teams_meeting_url || undefined,
      };

      if (isRecurring) {
        payload.recurrence_rule = buildRRule(rruleFreq, rruleDays, rruleEndType, rruleCount, rruleUntil);
      }

      const res = await api.post('/bookings', payload);

      // Show appropriate success message
      const isRecurringResult = Array.isArray(res.data?.created);
      const count = isRecurringResult ? res.data.created.length : 1;
      setSuccessMessage(
        isRecurringResult
          ? `Đã tạo ${count} lịch định kỳ thành công! 🎉`
          : 'Đặt phòng thành công! 🎉',
      );
      onSuccess();
      setTimeout(() => {
        onClose();
      }, 1500);
    } catch (err: unknown) {
      const error = err as { response?: { status?: number; data?: { detail?: string | { message?: string } } } };
      if (error.response?.status === 409) {
        const detail = error.response?.data?.detail;
        const msg = typeof detail === 'object' ? detail?.message : detail;
        setSubmitError(msg || 'Phòng đã được đặt trong khung giờ này. Vui lòng chọn thời gian khác.');
      } else {
        const detail = error.response?.data?.detail;
        setSubmitError(typeof detail === 'string' ? detail : 'Có lỗi xảy ra. Vui lòng thử lại.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Đặt Phòng Họp" size="lg">
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        {/* Title */}
        <div className="space-y-1">
          <Label htmlFor="title">
            Tiêu đề cuộc họp <span className="text-red-500">*</span>
          </Label>
          <Input
            id="title"
            placeholder="VD: Họp team tuần 1 tháng 6"
            {...register('title')}
          />
          {errors.title && (
            <p className="text-xs text-red-500">{errors.title.message}</p>
          )}
        </div>

        {/* Room */}
        <div className="space-y-1">
          <Label htmlFor="room_id">
            Phòng họp <span className="text-red-500">*</span>
          </Label>
          <select
            id="room_id"
            {...register('room_id')}
            className="flex h-10 w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          >
            <option value={0}>-- Chọn phòng họp --</option>
            {rooms.map((room) => (
              <option key={room.id} value={room.id}>
                {room.name} ({room.capacity} người
                {room.has_projector ? ', có máy chiếu' : ''})
                {room.location ? ` - ${room.location.name}` : ''}
              </option>
            ))}
          </select>
          {errors.room_id && (
            <p className="text-xs text-red-500">{errors.room_id.message}</p>
          )}
        </div>

        {/* Time */}
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1">
            <Label htmlFor="start_time">
              Giờ bắt đầu <span className="text-red-500">*</span>
            </Label>
            <Input id="start_time" type="datetime-local" {...register('start_time')} />
            {errors.start_time && (
              <p className="text-xs text-red-500">{errors.start_time.message}</p>
            )}
          </div>
          <div className="space-y-1">
            <Label htmlFor="end_time">
              Giờ kết thúc <span className="text-red-500">*</span>
            </Label>
            <Input id="end_time" type="datetime-local" {...register('end_time')} />
            {errors.end_time && (
              <p className="text-xs text-red-500">{errors.end_time.message}</p>
            )}
          </div>
        </div>

        {/* Attendees */}
        <div className="space-y-1">
          <Label htmlFor="attendees">Người tham dự</Label>
          <Input
            id="attendees"
            placeholder="email1@company.com, email2@company.com"
            {...register('attendees')}
          />
          <p className="text-xs text-gray-500">Nhập email cách nhau bằng dấu phẩy</p>
        </div>

        {/* Notes */}
        <div className="space-y-1">
          <Label htmlFor="notes">Ghi chú</Label>
          <textarea
            id="notes"
            rows={2}
            placeholder="Nội dung cuộc họp, agenda..."
            className="flex w-full rounded-md border border-gray-300 bg-white px-3 py-2 text-sm placeholder:text-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent resize-none"
            {...register('notes')}
          />
        </div>

        {/* Teams link */}
        <div className="space-y-1">
          <Label htmlFor="teams_meeting_url">Link Teams Meeting</Label>
          <Input
            id="teams_meeting_url"
            type="url"
            placeholder="https://teams.microsoft.com/..."
            {...register('teams_meeting_url')}
          />
          {errors.teams_meeting_url && (
            <p className="text-xs text-red-500">{errors.teams_meeting_url.message}</p>
          )}
        </div>

        {/* Auto Teams Meeting */}
        <div className="flex items-center gap-2">
          <div className="relative group">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                disabled={!enableAutoTeams}
                className="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
                {...register('auto_teams')}
              />
              <span className={`text-sm ${!enableAutoTeams ? 'text-gray-400' : 'text-gray-700'}`}>
                Tự động tạo Teams meeting link
              </span>
              {!enableAutoTeams && <Monitor className="h-4 w-4 text-gray-400" />}
            </label>
            {!enableAutoTeams && (
              <div className="absolute bottom-full left-0 mb-2 hidden group-hover:block z-10">
                <div className="bg-gray-800 text-white text-xs rounded px-2 py-1 whitespace-nowrap flex items-center gap-1">
                  <Info className="h-3 w-3" />
                  Cần IT cấu hình Azure App
                </div>
              </div>
            )}
          </div>
        </div>

        {/* ── Recurring options ─────────────────────────────────────────── */}
        <div className="border-t border-gray-200 pt-3 space-y-3">
            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="is_recurring"
                checked={isRecurring}
                onChange={(e) => setIsRecurring(e.target.checked)}
                className="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
              />
              <Label htmlFor="is_recurring" className="flex items-center gap-1.5 cursor-pointer font-medium">
                <RefreshCw className="h-3.5 w-3.5 text-blue-600" />
                Đặt lịch định kỳ
              </Label>
            </div>

            {isRecurring && (
              <div className="bg-blue-50 rounded-lg p-3 space-y-3">
                {/* Frequency */}
                <div className="space-y-1">
                  <Label className="text-xs">Tần suất</Label>
                  <select
                    value={rruleFreq}
                    onChange={(e) => setRruleFreq(e.target.value)}
                    className="flex h-8 w-full rounded-md border border-gray-300 bg-white px-3 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  >
                    <option value="WEEKLY">Hàng tuần</option>
                    <option value="MONTHLY">Hàng tháng</option>
                  </select>
                </div>

                {/* Days of week (only for WEEKLY) */}
                {rruleFreq === 'WEEKLY' && (
                  <div className="space-y-1.5">
                    <Label className="text-xs">Ngày trong tuần</Label>
                    <div className="flex gap-1 flex-wrap">
                      {WEEKDAYS.map(({ key, label }) => (
                        <button
                          key={key}
                          type="button"
                          onClick={() => toggleDay(key)}
                          className={`w-9 h-9 rounded-lg text-xs font-semibold transition-colors ${
                            rruleDays.includes(key)
                              ? 'bg-blue-600 text-white shadow-sm'
                              : 'bg-white border border-gray-300 text-gray-600 hover:border-blue-400'
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* End condition */}
                <div className="space-y-2">
                  <Label className="text-xs">Kết thúc</Label>
                  <div className="space-y-1.5">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="radio"
                        name="rrule_end"
                        checked={rruleEndType === 'count'}
                        onChange={() => setRruleEndType('count')}
                        className="text-blue-600"
                      />
                      <span className="text-sm text-gray-700">Sau</span>
                      <input
                        type="number"
                        min={1}
                        max={MAX_COUNT[rruleFreq] ?? 13}
                        value={rruleCount}
                        onChange={(e) => setRruleCount(Number(e.target.value))}
                        disabled={rruleEndType !== 'count'}
                        className="w-16 h-7 rounded border border-gray-300 px-2 text-sm text-center focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:opacity-50"
                      />
                      <span className="text-sm text-gray-700">lần</span>
                      <span className="text-xs text-gray-400">(tối đa {MAX_COUNT[rruleFreq] ?? 13})</span>
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="radio"
                        name="rrule_end"
                        checked={rruleEndType === 'until'}
                        onChange={() => setRruleEndType('until')}
                        className="text-blue-600"
                      />
                      <span className="text-sm text-gray-700">Đến ngày</span>
                      <input
                        type="date"
                        value={rruleUntil}
                        onChange={(e) => setRruleUntil(e.target.value)}
                        disabled={rruleEndType !== 'until'}
                        className="h-7 rounded border border-gray-300 px-2 text-sm focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:opacity-50"
                      />
                    </label>
                  </div>
                </div>

                {/* Preview */}
                <p className="text-xs text-blue-700 bg-blue-100 rounded px-2 py-1">
                  {buildRRule(rruleFreq, rruleDays, rruleEndType, rruleCount, rruleUntil)}
                </p>
              </div>
            )}
          </div>

        {/* Success */}
        {successMessage && (
          <div className="rounded-md bg-green-50 border border-green-200 px-4 py-3 flex items-center gap-2">
            <CheckCircle2 className="h-5 w-5 text-green-500 flex-shrink-0" />
            <p className="text-sm text-green-700 font-medium">{successMessage}</p>
          </div>
        )}

        {/* Error */}
        {submitError && (
          <div className="rounded-md bg-red-50 border border-red-200 px-4 py-3">
            <p className="text-sm text-red-700">{submitError}</p>
          </div>
        )}

        {/* Actions */}
        <div className="flex justify-end gap-3 pt-2">
          <Button type="button" variant="outline" onClick={onClose}>
            Huỷ
          </Button>
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting
              ? 'Đang đặt...'
              : isRecurring
              ? 'Đặt định kỳ'
              : 'Đặt phòng'}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
