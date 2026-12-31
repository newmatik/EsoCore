/**
 * @file light_sensor.h
 * @brief Light Sensor Implementation for EsoCore
 *
 * This file implements the light sensor module for EsoCore with comprehensive
 * environmental light monitoring including visible light, UV radiation,
 * infrared sensing, color analysis, and spectral measurements.
 *
 * Features:
 * - Visible light sensing (TSL2591, 0.002-32k lux range)
 * - UV radiation monitoring (VEML6075 UVA/UVB)
 * - Infrared temperature sensing (MLX90614)
 * - Color analysis (TCS34725 RGB with IR blocking)
 * - Spectral analysis (AS7341 10-channel spectral sensor)
 * - Multi-spectrum environmental monitoring
 *
 * @author EsoCore Development Team
 * @copyright Copyright © 2025 Newmatik. All rights reserved.
 * @license Apache License, Version 2.0
 */

#ifndef LIGHT_SENSOR_H
#define LIGHT_SENSOR_H

#include <stdint.h>
#include <stdbool.h>
#include "../../common/sensors/sensor_interface.h"
#include "../../common/sensors/sensor_codec.h"

#ifdef __cplusplus
extern "C" {
#endif

/* ============================================================================
 * Light Sensor Configuration
 * ============================================================================ */

typedef struct {
    esocore_sensor_config_t base_config;   /* Base sensor configuration */
    uint16_t visible_sample_rate_hz;       /* Visible light sample rate (1-100 Hz) */
    uint16_t uv_sample_rate_hz;            /* UV radiation sample rate (1-50 Hz) */
    uint16_t ir_temp_sample_rate_hz;       /* IR temperature sample rate (1-10 Hz) */
    uint16_t color_sample_rate_hz;         /* Color sensor sample rate (1-10 Hz) */
    uint16_t spectral_sample_rate_hz;      /* Spectral sensor sample rate (1-5 Hz) */
    bool enable_auto_gain_visible;         /* Auto-gain for visible light */
    bool enable_auto_gain_uv;              /* Auto-gain for UV sensor */
    bool enable_color_temperature;         /* Enable color temperature calculation */
    bool enable_lux_calculation;           /* Enable illuminance calculation */
    float uv_alarm_threshold_uwm2;         /* UV radiation alarm threshold (µW/m²) */
    float lux_alarm_low_threshold;         /* Low illuminance alarm (lux) */
    float lux_alarm_high_threshold;        /* High illuminance alarm (lux) */
    float temp_alarm_high_c;               /* High temperature alarm (°C) */
    float temp_alarm_low_c;                /* Low temperature alarm (°C) */
} light_sensor_config_t;

/* ============================================================================
 * Per-Sensor Measurement Data
 * ============================================================================ */

/* Visible light measurement (TSL2591) */
typedef struct {
    float lux;                             /* Illuminance (lux) */
    float infrared_raw;                    /* Infrared component (IR channel) */
    float visible_raw;                     /* Visible component (full minus IR) */
    float full_spectrum_raw;               /* Full spectrum component */
} light_visible_data_t;

/* UV radiation measurement (VEML6075) */
typedef struct {
    float uva_watts_per_m2;                /* UVA irradiance (W/m²) */
    float uvb_watts_per_m2;                /* UVB irradiance (W/m²) */
    float uv_index;                        /* UV Index (0-11+) */
} light_uv_data_t;

/* Color measurement (TCS34725) */
typedef struct {
    uint16_t red_counts;                   /* Red channel raw count */
    uint16_t green_counts;                 /* Green channel raw count */
    uint16_t blue_counts;                  /* Blue channel raw count */
    uint16_t clear_counts;                 /* Clear channel raw count */
    float color_temperature_kelvin;        /* Correlated color temperature (K) */
    float lux_from_color;                  /* Lux calculated from clear channel */
} light_color_data_t;

/* Spectral measurement (AS7341) */
typedef struct {
    float channel_data[10];                /* 10 spectral channel intensities */
    uint8_t flicker_frequency_hz;          /* Detected flicker frequency (0 = none) */
} light_spectral_data_t;

/* IR temperature measurement (MLX90614) */
typedef struct {
    float object_temperature_celsius;      /* Object temperature (°C) */
    float ambient_temperature_celsius;     /* Ambient temperature (°C) */
} light_ir_data_t;

/* Workplace lighting compliance assessment (OSHA/EU) */
typedef struct {
    bool illuminance_compliant;            /* Illuminance meets requirements */
    char illuminance_status[48];           /* Illuminance assessment text */
    bool uv_safety_compliant;              /* UV exposure within safe limits */
    char uv_safety_status[48];             /* UV safety assessment text */
    bool color_temperature_compliant;      /* Color temperature in acceptable range */
    char color_temperature_status[48];     /* Color temperature assessment text */
    bool overall_compliant;                /* All compliance checks passed */
    uint32_t assessment_timestamp;         /* Assessment timestamp */
} light_workplace_compliance_t;

/* Environmental light pollution analysis */
typedef struct {
    char pollution_level[48];              /* Light pollution level text */
    float sky_brightness_index;            /* Sky brightness index (0-4) */
    char ecological_impact[64];            /* Ecological impact assessment text */
    uint32_t assessment_timestamp;         /* Assessment timestamp */
} light_environmental_analysis_t;

/* ============================================================================
 * Light Sensor Data
 * ============================================================================ */

typedef struct {
    /* Per-sensor measurements */
    light_visible_data_t visible_data;     /* Visible light measurement */
    light_uv_data_t uv_data;               /* UV radiation measurement */
    light_color_data_t color_data;         /* Color measurement */
    light_spectral_data_t spectral_data;   /* Spectral measurement */
    light_ir_data_t ir_data;               /* IR temperature measurement */

    /* Derived assessments */
    light_workplace_compliance_t workplace_compliance;     /* Workplace compliance */
    light_environmental_analysis_t environmental_analysis; /* Light pollution analysis */
    uint8_t light_quality_score;           /* Overall light quality score (0-100) */
    char condition_description[64];        /* Condition description */

    /* Visible Light Sensor (TSL2591) */
    float illuminance_lux;                 /* Illuminance in lux */
    uint16_t channel0_raw;                 /* Full spectrum raw count */
    uint16_t channel1_raw;                 /* IR spectrum raw count */
    float infrared_ratio;                  /* IR to full spectrum ratio */
    uint8_t gain_visible;                  /* Current gain setting */

    /* UV Radiation Sensor (VEML6075) */
    float uva_intensity_uwm2;              /* UVA intensity (µW/m²) */
    float uvb_intensity_uwm2;              /* UVB intensity (µW/m²) */
    float uv_index;                        /* UV Index (0-11+) */
    uint8_t gain_uv;                       /* Current UV gain setting */

    /* IR Temperature Sensor (MLX90614) */
    float object_temperature_c;            /* Object temperature (°C) */
    float ambient_temperature_c;           /* Ambient temperature (°C) */
    float emissivity;                      /* Current emissivity setting */

    /* Color Sensor (TCS34725) */
    uint16_t red_raw;                      /* Red channel raw count */
    uint16_t green_raw;                    /* Green channel raw count */
    uint16_t blue_raw;                     /* Blue channel raw count */
    uint16_t clear_raw;                    /* Clear channel raw count */
    float color_temperature_k;             /* Color temperature (K) */
    float lux_from_color;                  /* Lux calculated from color sensor */

    /* Spectral Sensor (AS7341) */
    uint16_t spectral_channels[10];        /* 10 spectral channel measurements */
    float dominant_wavelength_nm;          /* Dominant wavelength (nm) */
    float peak_intensity;                  /* Peak spectral intensity */

    /* System Status */
    uint8_t sensor_status;                 /* Sensor status flags */
    uint32_t timestamp;                    /* Measurement timestamp */
} light_sensor_data_t;

/* ============================================================================
 * Light Sensor Status
 * ============================================================================ */

typedef struct {
    esocore_sensor_status_t base_status;   /* Base sensor status */
    uint32_t measurements_taken;           /* Measurements since start */
    uint32_t last_measurement_time;        /* Timestamp of last measurement */
    bool calibration_valid;                /* Calibration data is valid */
} light_sensor_status_t;

/* ============================================================================
 * Spectral Channels (AS7341)
 * ============================================================================ */

#define SPECTRAL_CHANNEL_415NM   0   /* Violet (415nm) */
#define SPECTRAL_CHANNEL_445NM   1   /* Indigo (445nm) */
#define SPECTRAL_CHANNEL_480NM   2   /* Blue (480nm) */
#define SPECTRAL_CHANNEL_515NM   3   /* Cyan (515nm) */
#define SPECTRAL_CHANNEL_555NM   4   /* Green (555nm) */
#define SPECTRAL_CHANNEL_590NM   5   /* Yellow (590nm) */
#define SPECTRAL_CHANNEL_630NM   6   /* Orange (630nm) */
#define SPECTRAL_CHANNEL_680NM   7   /* Red (680nm) */
#define SPECTRAL_CHANNEL_CLEAR   8   /* Clear channel */
#define SPECTRAL_CHANNEL_NIR     9   /* Near IR (910nm) */

/* ============================================================================
 * Status Flags
 * ============================================================================ */

#define LIGHT_STATUS_VISIBLE_READY     (1 << 0)
#define LIGHT_STATUS_UV_READY         (1 << 1)
#define LIGHT_STATUS_IR_READY         (1 << 2)
#define LIGHT_STATUS_COLOR_READY      (1 << 3)
#define LIGHT_STATUS_SPECTRAL_READY   (1 << 4)
#define LIGHT_STATUS_VISIBLE_SATURATED (1 << 5)
#define LIGHT_STATUS_UV_SATURATED     (1 << 6)
#define LIGHT_STATUS_I2C_ERROR        (1 << 7)

/* ============================================================================
 * Function Prototypes
 * ============================================================================ */

/**
 * @brief Initialize light sensor suite
 *
 * @param config Pointer to sensor configuration
 * @return true if initialization successful, false otherwise
 */
bool light_sensor_init(const light_sensor_config_t *config);

/**
 * @brief Deinitialize light sensor suite
 *
 * @return true if deinitialization successful, false otherwise
 */
bool light_sensor_deinit(void);

/**
 * @brief Start light measurement
 *
 * @return true if measurement started successfully, false otherwise
 */
bool light_sensor_start_measurement(void);

/**
 * @brief Stop light measurement
 *
 * @return true if measurement stopped successfully, false otherwise
 */
bool light_sensor_stop_measurement(void);

/**
 * @brief Configure light sensor
 *
 * @param config Pointer to new sensor configuration
 * @return true if configuration applied, false otherwise
 */
bool light_sensor_configure(const light_sensor_config_t *config);

/**
 * @brief Read light sensor data
 *
 * @param data Pointer to data structure to fill
 * @param timeout_ms Read timeout (ms)
 * @return true if data read successfully, false otherwise
 */
bool light_sensor_read_data(light_sensor_data_t *data, uint32_t timeout_ms);

/**
 * @brief Perform sensor self-test
 *
 * @return true if self-test passed, false otherwise
 */
bool light_sensor_self_test(void);

/**
 * @brief Get sensor status
 *
 * @param status Pointer to status structure to fill
 * @return true if status retrieved successfully, false otherwise
 */
bool light_sensor_get_status(light_sensor_status_t *status);

/**
 * @brief Calibrate all light sensors
 *
 * @return true if calibration successful, false otherwise
 */
bool light_sensor_calibrate(void);

/**
 * @brief Calculate overall light condition score
 *
 * @param visible_data Visible light measurement
 * @param uv_data UV radiation measurement
 * @param color_data Color measurement
 * @param spectral_data Spectral measurement
 * @return Light quality score (0-100)
 */
uint8_t light_sensor_calculate_condition(const light_visible_data_t *visible_data,
                                       const light_uv_data_t *uv_data,
                                       const light_color_data_t *color_data,
                                       const light_spectral_data_t *spectral_data);

/**
 * @brief Get light sensor capabilities
 *
 * @return Pointer to static capabilities structure
 */
const esocore_sensor_capabilities_t *light_sensor_get_capabilities(void);

/**
 * @brief Get light sensor configuration
 *
 * @param config Pointer to configuration structure to fill
 * @return true if configuration retrieved, false otherwise
 */
bool light_sensor_get_configuration(light_sensor_config_t *config);

/**
 * @brief Export light sensor data
 *
 * @param data Pointer to data to export
 * @param filename Target file name
 * @param format Export format identifier
 * @return true if export successful, false otherwise
 */
bool light_sensor_export_data(const light_sensor_data_t *data,
                            const char *filename, uint8_t format);

/* ============================================================================
 * Bus Payload (layout rules: common/sensors/sensor_codec.h)
 * ============================================================================ */

/** Encoded size of a reading, header included */
#define LIGHT_SENSOR_DATA_WIRE_SIZE 519U

/** Walks every field of a reading in declaration order (encode, decode or fill) */
void light_sensor_codec(esocore_codec_t *codec, light_sensor_data_t *data);

/**
 * @brief Serialise a reading for esocore_protocol_send_sensor_data()
 *
 * @return Bytes written (LIGHT_SENSOR_DATA_WIRE_SIZE), or 0 if capacity is too small
 */
uint32_t light_sensor_encode_data(const light_sensor_data_t *data, uint8_t *buffer, uint32_t capacity);

/**
 * @brief Parse a reading serialised by light_sensor_encode_data()
 *
 * @return false if the length, device type, layout version or a bool byte is wrong
 */
bool light_sensor_decode_data(const uint8_t *buffer, uint32_t length, light_sensor_data_t *data);

#ifdef __cplusplus
}
#endif

#endif /* LIGHT_SENSOR_H */
