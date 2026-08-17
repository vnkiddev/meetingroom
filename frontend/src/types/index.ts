export interface Location {
  id: number;
  name: string;
  alias?: string;
  address: string;
}

export interface Room {
  id: number;
  name: string;
  alias?: string;
  capacity: number;
  has_projector: boolean;
  has_camera: boolean;
  location_id: number;
  is_active: boolean;
  location?: Location;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: string;
  location_preference?: string;
}

export interface Booking {
  id: number;
  room_id: number;
  user_id: number;
  title: string;
  start_time: string;
  end_time: string;
  attendees?: string;
  notes?: string;
  teams_meeting_url?: string;
  recurrence_rule?: string;
  parent_booking_id?: number;
  room?: Room;
  user?: User;
  created_at: string;
}

export interface BookingCreate {
  room_id: number;
  title: string;
  start_time: string;
  end_time: string;
  attendees?: string;
  notes?: string;
  teams_meeting_url?: string;
  recurrence_rule?: string;
}

export interface FilterState {
  location_id: string;
  min_capacity: string;
  has_projector: boolean;
  has_camera: boolean;
}
