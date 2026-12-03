#pragma once
typedef void* esp_timer_handle_t; enum{ESP_TIMER_TASK=0};
struct esp_timer_create_args_t{void(*callback)(void*);const char*name;int dispatch_method;bool skip_unhandled_events;};
int esp_timer_create(const esp_timer_create_args_t*,esp_timer_handle_t*); int esp_timer_start_periodic(esp_timer_handle_t,uint64_t);
