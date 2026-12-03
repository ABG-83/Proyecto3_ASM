#pragma once
using esp_timer_handle_t=void*;
constexpr int ESP_TIMER_TASK=0;
struct esp_timer_create_args_t{void(*callback)(void*);const char* name;int dispatch_method;bool skip_unhandled_events;};
inline int esp_timer_create(esp_timer_create_args_t*,esp_timer_handle_t*){return ESP_OK;}
inline int esp_timer_start_periodic(esp_timer_handle_t,int){return ESP_OK;}
