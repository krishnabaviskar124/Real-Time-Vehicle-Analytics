-- PostgreSQL schema for Real-Time Vehicle Analytics System
-- Database: vehicle_analytics
-- Verified against existing public.vehicle_events table metadata.

CREATE TABLE IF NOT EXISTS public.vehicle_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY,
    vehicle_id VARCHAR(100),
    vehicle_type VARCHAR(50) NOT NULL,
    vehicle_color VARCHAR(50),
    direction VARCHAR(20),
    event_type VARCHAR(50) NOT NULL,
    confidence NUMERIC(5, 4),
    crossing_line VARCHAR(100),
    detected_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT vehicle_events_pkey PRIMARY KEY (id)
);

CREATE INDEX IF NOT EXISTS idx_vehicle_events_color
    ON public.vehicle_events USING btree (vehicle_color);

CREATE INDEX IF NOT EXISTS idx_vehicle_events_detected_at
    ON public.vehicle_events USING btree (detected_at DESC);

CREATE INDEX IF NOT EXISTS idx_vehicle_events_type
    ON public.vehicle_events USING btree (vehicle_type);
