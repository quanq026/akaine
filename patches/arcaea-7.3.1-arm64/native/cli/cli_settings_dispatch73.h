#include "settings_controls73.h"
#include "settings_panel73.h"

int pending_setting=0;

inline int settings_extra_toggle_id(const char* action, int logical_val, int* native_out) {
    using namespace settings_panel_cli;
    if (!strncmp(action,"pure_late_early:",16)) { *native_out = logical_val; return ET_PureLateEarly; }
    // Show Potential native options order: 0=Enabled, 1=Disabled
    if (!strncmp(action,"show_potential:",15)) { *native_out = (logical_val ? 0 : 1); return ET_ShowPotential; }
    if (!strncmp(action,"skill_display:",14)) { *native_out = logical_val; return ET_SkillDisplay; }
    if (!strncmp(action,"pause_type:",11)) { *native_out = logical_val; return ET_PauseType; }
    if (!strncmp(action,"audio_preset:",13)) { *native_out = logical_val; return ET_AudioPreset; }
    if (!strncmp(action,"colorblind:",11)) { *native_out = logical_val; return ET_Colorblind; }
    if (!strncmp(action,"fr_pm_indicator:",16)) { *native_out = logical_val; return ET_FrPmIndicator; }
    if (!strncmp(action,"late_early_pos:",15)) { *native_out = logical_val; return ET_LateEarlyPos; }
    if (!strncmp(action,"low_res:",8)) { *native_out = logical_val; return ET_LowRes; }
    if (!strncmp(action,"show_touches:",13)) { *native_out = logical_val; return ET_ShowTouches; }
    return -1;
}

bool settings_confirmed(const char* action,const settings_panel_cli::View& panel,
                        const settings_cli::View& preference,int expected) {
    if (!strncmp(action,"april_fools:",12)) {
        return cli_ui73::perf_april_fools_get() == expected;
    }
    if (!panel.available || panel.blocked || panel.reason) return false;
    if (!strcmp(action,"open")) return panel.panel && panel.close_button && preference.panel_open;
    if (!strcmp(action,"close")) return !panel.panel && panel.open_button && !preference.panel_open;
    if (!panel.panel || !preference.available || !preference.panel_open) return false;
    if (!strncmp(action,"fps:",4))
        return panel.high_framerate.node && panel.high_framerate.current==expected &&
               preference.high_framerate==expected;
    if (!strncmp(action,"speed:",6))
        return panel.note_speed.node && panel.note_speed.current==expected &&
               preference.highspeed_int==expected;
    if (!strncmp(action,"offset:",7))
        return panel.offset.node && panel.offset.current==expected &&
            (preference.audio_preset?preference.offset_bluetooth:preference.offset_normal)==expected;
    if (!strncmp(action,"note_volume:",12))
        return panel.note_volume.node && panel.note_volume.current==expected;
    int native_val = expected;
    const int tid = settings_extra_toggle_id(action, expected, &native_val);
    if (tid >= 0) {
        return panel.toggles[tid].node && panel.toggles[tid].current == native_val;
    }
    return false;
}

const char* settings_action(const char* action,Reader& reader,const settings_panel_cli::View& panel,
                             const settings_cli::View& preference,int value) {
    if (!strncmp(action,"april_fools:",12)) {
        return cli_ui73::perf_april_fools_set(value != 0, true) ? nullptr : "APRIL_FOOLS_UNAVAILABLE";
    }
    if (!strcmp(action,"open")) return settings_panel_cli::open(reader,panel);
    if (!strcmp(action,"close")) return settings_panel_cli::close(reader,panel);
    if (!strncmp(action,"fps:",4))
        return settings_panel_cli::set_fps(reader,panel,value,preference.available?preference.high_framerate:-1);
    if (!strncmp(action,"speed:",6)) return settings_panel_cli::set_speed(reader,panel,value);
    if (!strncmp(action,"offset:",7)) return settings_panel_cli::set_offset(reader,panel,value);
    if (!strncmp(action,"note_volume:",12)) return settings_panel_cli::set_note_volume(reader,panel,value);
    int native_val = value;
    const int tid = settings_extra_toggle_id(action, value, &native_val);
    if (tid >= 0) {
        return settings_panel_cli::set_toggle(reader, panel, settings_panel_cli::ExtraToggleId(tid), native_val);
    }
    return "INVALID_ARGUMENT";
}
