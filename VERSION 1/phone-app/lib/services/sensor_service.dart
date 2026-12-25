// MineGuard — Sensor Service
// Samples accelerometer, gyroscope, rotation vector at ~50Hz
// Computes 10-second feature windows internally

import 'dart:async';
import 'dart:math';
import 'package:flutter/foundation.dart';
import 'package:sensors_plus/sensors_plus.dart';

class FeaturePacket {
  final String nodeId;
  final String windowStart;
  final String windowEnd;

  // Orientation
  final double rollMean, rollStd, pitchMean, pitchStd;
  final double rollRange, pitchRange, orientationChange;

  // Acceleration
  final double accRms, accPeak, accMean, accStd;
  final double jerkRms, jerkMean;

  // Gyroscope
  final double gyroRms, gyroPeak, gyroMean;

  // Environmental
  final double? pressure;

  // Metadata
  final int sampleCount;
  final double battery;

  const FeaturePacket({
    required this.nodeId,
    required this.windowStart,
    required this.windowEnd,
    required this.rollMean, required this.rollStd,
    required this.pitchMean, required this.pitchStd,
    required this.rollRange, required this.pitchRange,
    required this.orientationChange,
    required this.accRms, required this.accPeak,
    required this.accMean, required this.accStd,
    required this.jerkRms, required this.jerkMean,
    required this.gyroRms, required this.gyroPeak,
    required this.gyroMean,
    this.pressure,
    required this.sampleCount,
    required this.battery,
  });

  Map<String, dynamic> toJson() => {
    'type':            'feature_packet',
    'node_id':         nodeId,
    'window_start':    windowStart,
    'window_end':      windowEnd,
    'roll_mean':       rollMean,
    'roll_std':        rollStd,
    'pitch_mean':      pitchMean,
    'pitch_std':       pitchStd,
    'roll_range':      rollRange,
    'pitch_range':     pitchRange,
    'orientation_change': orientationChange,
    'acc_rms':         accRms,
    'acc_peak':        accPeak,
    'acc_mean':        accMean,
    'acc_std':         accStd,
    'jerk_rms':        jerkRms,
    'jerk_mean':       jerkMean,
    'gyro_rms':        gyroRms,
    'gyro_peak':       gyroPeak,
    'gyro_mean':       gyroMean,
    'pressure':        pressure,
    'sample_count':    sampleCount,
    'battery':         battery,
  };
}

// ── Sensor sample accumulators ─────────────────────────────────────────────────
class _AccumSample {
  double ax = 0, ay = 0, az = 0;    // m/s²
  double gx = 0, gy = 0, gz = 0;    // rad/s
  double roll = 0, pitch = 0;        // degrees (from rotation vector)
  DateTime timestamp = DateTime.now();
}

class SensorService extends ChangeNotifier {
  static const int windowDurationSec = 10;

  String _nodeId = 'MG-01';
  String get nodeId => _nodeId;
  set nodeId(String v) { _nodeId = v; notifyListeners(); }

  double _battery = 100.0;
  double get battery => _battery;

  // Current live readings (for UI)
  double accRms = 0, gyroRms = 0, rollDeg = 0, pitchDeg = 0;
  double anomalyScore = 0;
  String riskLevel = 'NORMAL';

  // Sampling state
  final List<_AccumSample> _window = [];
  StreamSubscription? _accSub, _gyroSub, _rotSub;
  Timer? _windowTimer;
  _AccumSample _latest = _AccumSample();

  // Callback when a 10s window is ready
  Function(FeaturePacket)? onPacketReady;

  // ── Start / Stop ─────────────────────────────────────────────────────────────
  void startSampling() {
    _window.clear();

    // Accelerometer: ~50Hz (SENSOR_DELAY_GAME)
    _accSub = accelerometerEventStream(
      samplingPeriod: const Duration(milliseconds: 20),
    ).listen((e) {
      _latest.ax = e.x; _latest.ay = e.y; _latest.az = e.z;
      _captureSample();
    });

    // Gyroscope: ~50Hz
    _gyroSub = gyroscopeEventStream(
      samplingPeriod: const Duration(milliseconds: 20),
    ).listen((e) {
      _latest.gx = e.x; _latest.gy = e.y; _latest.gz = e.z;
    });

    // Rotation vector: roll + pitch
    _rotSub = userAccelerometerEventStream(
      samplingPeriod: const Duration(milliseconds: 20),
    ).listen((e) {
      // Approximate roll + pitch from accelerometer if rotation vector unavailable
      final ax = e.x, ay = e.y, az = e.z;
      _latest.roll  = atan2(ay, sqrt(ax * ax + az * az)) * 180 / pi;
      _latest.pitch = atan2(-ax, sqrt(ay * ay + az * az)) * 180 / pi;
    });

    // Every 10s: compute features and emit packet
    _windowTimer = Timer.periodic(
      const Duration(seconds: windowDurationSec),
      (_) => _computeAndEmit(),
    );
  }

  void stopSampling() {
    _accSub?.cancel();
    _gyroSub?.cancel();
    _rotSub?.cancel();
    _windowTimer?.cancel();
    _window.clear();
  }

  void _captureSample() {
    _window.add(_AccumSample()
      ..ax = _latest.ax ..ay = _latest.ay ..az = _latest.az
      ..gx = _latest.gx ..gy = _latest.gy ..gz = _latest.gz
      ..roll = _latest.roll ..pitch = _latest.pitch
      ..timestamp = DateTime.now());
  }

  // ── Feature computation ────────────────────────────────────────────────────
  void _computeAndEmit() {
    if (_window.length < 5) return;

    final samples = List<_AccumSample>.from(_window);
    _window.clear();

    final startTs = samples.first.timestamp.toIso8601String();
    final endTs   = samples.last.timestamp.toIso8601String();

    // Acceleration magnitudes
    final accMags = samples.map((s) =>
      sqrt(s.ax * s.ax + s.ay * s.ay + s.az * s.az)).toList();

    // Gyro magnitudes
    final gyroMags = samples.map((s) =>
      sqrt(s.gx * s.gx + s.gy * s.gy + s.gz * s.gz)).toList();

    final rolls  = samples.map((s) => s.roll).toList();
    final pitches = samples.map((s) => s.pitch).toList();

    // Stats helpers
    double mean(List<double> l) => l.reduce((a, b) => a + b) / l.length;
    double std(List<double> l, double m) {
      final v = l.map((x) => (x - m) * (x - m)).reduce((a, b) => a + b) / l.length;
      return sqrt(v);
    }
    double rms(List<double> l) => sqrt(l.map((x) => x * x).reduce((a, b) => a + b) / l.length);

    final aRms  = rms(accMags);
    final aMean = mean(accMags);
    final aStd  = std(accMags, aMean);
    final aPeak = accMags.reduce(max);

    // Jerk: discrete derivative of acceleration magnitude
    final jerks = <double>[];
    for (int i = 1; i < accMags.length; i++) {
      final dt = samples[i].timestamp.difference(samples[i-1].timestamp).inMilliseconds / 1000.0;
      if (dt > 0) jerks.add((accMags[i] - accMags[i-1]).abs() / dt);
    }
    final jRms  = jerks.isEmpty ? 0.0 : rms(jerks);
    final jMean = jerks.isEmpty ? 0.0 : mean(jerks);

    final gRms  = rms(gyroMags);
    final gMean = mean(gyroMags);
    final gPeak = gyroMags.reduce(max);

    final rMean = mean(rolls);
    final rStd  = std(rolls, rMean);
    final rRange = rolls.reduce(max) - rolls.reduce(min);

    final pMean = mean(pitches);
    final pStd  = std(pitches, pMean);
    final pRange = pitches.reduce(max) - pitches.reduce(min);

    // Orientation change: total angular displacement
    double orientChange = 0;
    for (int i = 1; i < samples.length; i++) {
      orientChange += sqrt(
        pow(samples[i].roll - samples[i-1].roll, 2) +
        pow(samples[i].pitch - samples[i-1].pitch, 2),
      );
    }

    // Update live UI values
    accRms  = aRms;
    gyroRms = gRms;
    rollDeg  = rMean;
    pitchDeg = pMean;
    notifyListeners();

    final packet = FeaturePacket(
      nodeId:           _nodeId,
      windowStart:      startTs,
      windowEnd:        endTs,
      rollMean:         rMean,  rollStd:  rStd,
      pitchMean:        pMean,  pitchStd: pStd,
      rollRange:        rRange, pitchRange: pRange,
      orientationChange: orientChange,
      accRms:           aRms,   accPeak: aPeak,
      accMean:          aMean,  accStd:  aStd,
      jerkRms:          jRms,   jerkMean: jMean,
      gyroRms:          gRms,   gyroPeak: gPeak,
      gyroMean:         gMean,
      pressure:         null,   // add barometer integration here
      sampleCount:      samples.length,
      battery:          _battery,
    );

    onPacketReady?.call(packet);
  }

  void updateBattery(double level) {
    _battery = level;
    notifyListeners();
  }

  void updateRiskState(double score, String level) {
    anomalyScore = score;
    riskLevel = level;
    notifyListeners();
  }
}
