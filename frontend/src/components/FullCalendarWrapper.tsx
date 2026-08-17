'use client';

import React, { useCallback, useEffect, useState } from 'react';
import FullCalendar from '@fullcalendar/react';
import resourceTimeGridPlugin from '@fullcalendar/resource-timegrid';
import dayGridPlugin from '@fullcalendar/daygrid';
import timeGridPlugin from '@fullcalendar/timegrid';
import interactionPlugin from '@fullcalendar/interaction';
import { DatesSetArg, EventClickArg, DateSelectArg } from '@fullcalendar/core';
import { Room, Booking } from '@/types';
import { getLocationColor } from '@/lib/utils';

interface FullCalendarWrapperProps {
  rooms: Room[];
  bookings: Booking[];
  onDateRangeChange: (start: string, end: string) => void;
  onSelectSlot: (roomId: number | undefined, start: Date, end: Date) => void;
  onEventClick: (bookingId: number) => void;
}

function useWindowWidth() {
  const [width, setWidth] = useState(typeof window !== 'undefined' ? window.innerWidth : 1024);
  useEffect(() => {
    const handleResize = () => setWidth(window.innerWidth);
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);
  return width;
}

export default function FullCalendarWrapper({
  rooms,
  bookings,
  onDateRangeChange,
  onSelectSlot,
  onEventClick,
}: FullCalendarWrapperProps) {
  const windowWidth = useWindowWidth();
  const isMobile = windowWidth < 768;

  // Map rooms to FullCalendar resources
  const resources = rooms.map((room) => ({
    id: String(room.id),
    title: room.name,
    extendedProps: {
      capacity: room.capacity,
      has_projector: room.has_projector,
      location: room.location,
    },
  }));

  // Map bookings to FullCalendar events
  const events = bookings.map((booking) => ({
    id: String(booking.id),
    resourceId: String(booking.room_id),
    title: booking.title,
    start: booking.start_time,
    end: booking.end_time,
    backgroundColor: getLocationColor(booking.room?.location?.name),
    borderColor: getLocationColor(booking.room?.location?.name),
    extendedProps: {
      bookingId: booking.id,
      organizer: booking.user?.full_name,
      attendees: booking.attendees,
      notes: booking.notes,
      teams_url: booking.teams_meeting_url,
    },
  }));

  const handleDatesSet = useCallback(
    (arg: DatesSetArg) => {
      onDateRangeChange(arg.start.toISOString(), arg.end.toISOString());
    },
    [onDateRangeChange]
  );

  const handleSelect = useCallback(
    (arg: DateSelectArg) => {
      const resourceId = (arg as { resource?: { id: string } }).resource?.id;
      const roomId = resourceId ? Number(resourceId) : undefined;
      onSelectSlot(roomId, arg.start, arg.end);
    },
    [onSelectSlot]
  );

  const handleEventClick = useCallback(
    (arg: EventClickArg) => {
      const bookingId = arg.event.extendedProps.bookingId as number;
      onEventClick(bookingId);
    },
    [onEventClick]
  );

  // Resource label renderer
  const renderResourceLabel = (arg: {
    resource: { title: string; extendedProps: { capacity: number; has_projector: boolean; location?: { name: string } } };
  }) => {
    const { capacity, has_projector, location } = arg.resource.extendedProps;
    return (
      <div className="text-center py-1 px-1">
        <p className="font-semibold text-gray-800 text-xs leading-tight truncate">
          {arg.resource.title}
        </p>
        <div className="flex items-center justify-center gap-1 mt-0.5">
          <span className="text-xs text-gray-500">{capacity} người</span>
          {has_projector && (
            <span className="text-xs text-blue-500">• 📽</span>
          )}
        </div>
        {location && (
          <p className="text-xs text-gray-400 truncate">{location.name}</p>
        )}
      </div>
    );
  };

  const initialView = isMobile ? 'timeGridDay' : 'resourceTimeGridDay';

  return (
    <div className="h-full bg-white rounded-xl shadow-sm border border-gray-200 overflow-hidden">
      <div className="h-full p-3">
        <FullCalendar
          key={rooms.map((r) => r.id).join('-')}
          schedulerLicenseKey="CC-Attribution-NonCommercial-NoDerivatives"
          plugins={[resourceTimeGridPlugin, dayGridPlugin, timeGridPlugin, interactionPlugin]}
          initialView={initialView}
          resources={resources}
          events={events}
          headerToolbar={{
            left: 'prev,next today',
            center: 'title',
            right: isMobile
              ? 'timeGridDay,dayGridMonth'
              : 'resourceTimeGridDay,timeGridWeek,dayGridMonth',
          }}
          slotMinTime="07:00:00"
          slotMaxTime="22:00:00"
          slotDuration="00:30:00"
          slotLabelInterval="01:00:00"
          selectable={true}
          selectMirror={true}
          dayMaxEvents={true}
          allDaySlot={false}
          nowIndicator={true}
          weekends={true}
          locale="vi"
          buttonText={{
            today: 'Hôm nay',
            month: 'Tháng',
            week: 'Tuần',
            day: 'Ngày',
          }}
          datesSet={handleDatesSet}
          select={handleSelect}
          eventClick={handleEventClick}
          resourceLabelContent={renderResourceLabel}
          height="100%"
          stickyHeaderDates={true}
          eventTimeFormat={{
            hour: '2-digit',
            minute: '2-digit',
            hour12: false,
          }}
          slotLabelFormat={{
            hour: '2-digit',
            minute: '2-digit',
            hour12: false,
          }}
          eventContent={(arg) => (
            <div className="overflow-hidden h-full px-1 py-0.5">
              <p className="text-xs font-semibold leading-tight truncate">{arg.event.title}</p>
              {arg.event.extendedProps.organizer && (
                <p className="text-xs opacity-80 truncate leading-tight">
                  {arg.event.extendedProps.organizer}
                </p>
              )}
            </div>
          )}
        />
      </div>
    </div>
  );
}
