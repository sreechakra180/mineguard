// MineGuard — Node Screen (MODE 1: Deployment)
// Shows real-time sensor data, connection status, anomaly score, and incoming alerts.

import 'dart:async';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../services/sensor_service.dart';
import '../services/websocket_service.dart';
import '../services/alert_service.dart';
import '../theme/app_theme.dart';

class NodeScreen extends StatefulWidget {
  const NodeScreen({super.key});

  @override
  State<NodeScreen> createState() => _NodeScreenState();
}

class _NodeScreenState extends State<NodeScreen> with SingleTickerProviderStateMixin {
  late AnimationController _pulseCtrl;
  late Animation<double> _pulseAnim;
  StreamSubscription? _alertSub;

  @override
  void initState() {
    super.initState();
    _pulseCtrl = AnimationController(vsync: this, duration: const Duration(seconds: 2))
      ..repeat(reverse: true);
    _pulseAnim = Tween<double>(begin: 0.8, end: 1.0).animate(
      CurvedAnimation(parent: _pulseCtrl, curve: Curves.easeInOut),
    );

    WidgetsBinding.instance.addPostFrameCallback((_) => _startAll());
  }

  void _startAll() {
    final sensor = context.read<SensorService>();
    final ws     = context.read<WebSocketService>();
    final alerts = context.read<AlertService>();

    // Wire sensor → websocket
    sensor.onPacketReady = (packet) {
      ws.sendFeaturePacket(packet);
    };

    // Wire WS alerts → alert service
    ws.onAlert = (msg) => alerts.processAlert(msg);

    // ACK: update risk state
    ws.onAck = (msg) {
      final score = (msg['anomaly_score'] as num?)?.toDouble() ?? 0.0;
      final level = msg['risk_level']?.toString() ?? 'NORMAL';
      sensor.updateRiskState(score, level);
    };

    sensor.startSampling();
    ws.connect();
  }

  @override
  void dispose() {
    _pulseCtrl.dispose();
    context.read<SensorService>().stopSampling();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Consumer3<SensorService, WebSocketService, AlertService>(
      builder: (ctx, sensor, ws, alerts, _) {
        final riskColor = AppTheme.riskColor(sensor.riskLevel);
        final isConnected = ws.isConnected;

        return Scaffold(
          backgroundColor: AppTheme.bgVoid,
          appBar: AppBar(
            title: Text(sensor.nodeId),
            backgroundColor: AppTheme.bgDeep,
            leading: IconButton(
              icon: const Icon(Icons.arrow_back_ios_new_rounded, size: 18),
              onPressed: () {
                sensor.stopSampling();
                ws.disconnect();
                Navigator.of(context).pushReplacementNamed('/');
              },
            ),
            actions: [
              // Connection status
              Padding(
                padding: const EdgeInsets.only(right: 16),
                child: Row(
                  children: [
                    Container(
                      width: 8, height: 8,
                      decoration: BoxDecoration(
                        color: isConnected ? AppTheme.emerald : AppTheme.amber,
                        shape: BoxShape.circle,
                        boxShadow: [BoxShadow(
                          color: (isConnected ? AppTheme.emerald : AppTheme.amber).withOpacity(0.5),
                          blurRadius: 6, spreadRadius: 2,
                        )],
                      ),
                    ),
                    const SizedBox(width: 6),
                    Text(
                      isConnected ? 'Connected' : 'Connecting…',
                      style: Theme.of(context).textTheme.bodySmall!
                          .copyWith(color: isConnected ? AppTheme.emerald : AppTheme.amber),
                    ),
                  ],
                ),
              ),
            ],
          ),
          body: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Column(
              children: [
                // ── Risk indicator ──────────────────────────────────────────
                AnimatedBuilder(
                  animation: _pulseAnim,
                  builder: (_, __) => Container(
                    width: double.infinity,
                    padding: const EdgeInsets.symmetric(vertical: 28),
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: riskColor.withOpacity(0.4)),
                      gradient: RadialGradient(
                        colors: [
                          riskColor.withOpacity(0.12 * _pulseAnim.value),
                          Colors.transparent,
                        ],
                        radius: 1.5,
                      ),
                    ),
                    child: Column(
                      children: [
                        Text(
                          sensor.riskLevel,
                          style: TextStyle(
                            fontSize: 28, fontWeight: FontWeight.w800,
                            color: riskColor, letterSpacing: 0.06,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          'Anomaly Score: ${sensor.anomalyScore.toStringAsFixed(3)}',
                          style: const TextStyle(color: AppTheme.textSecondary, fontSize: 13),
                        ),
                        const SizedBox(height: 12),
                        // Score bar
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 40),
                          child: ClipRRect(
                            borderRadius: BorderRadius.circular(4),
                            child: LinearProgressIndicator(
                              value: sensor.anomalyScore,
                              backgroundColor: AppTheme.bgSurface,
                              color: riskColor,
                              minHeight: 6,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),

                const SizedBox(height: 20),

                // ── Sensor metrics grid ─────────────────────────────────────
                GridView.count(
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  crossAxisCount: 2,
                  childAspectRatio: 1.8,
                  crossAxisSpacing: 12,
                  mainAxisSpacing: 12,
                  children: [
                    _MetricCard(
                      label: 'Accel RMS',
                      value: '${sensor.accRms.toStringAsFixed(2)} m/s²',
                      icon: Icons.vibration,
                      color: AppTheme.cyan,
                    ),
                    _MetricCard(
                      label: 'Gyro RMS',
                      value: '${sensor.gyroRms.toStringAsFixed(3)} r/s',
                      icon: Icons.rotate_right,
                      color: AppTheme.violet,
                    ),
                    _MetricCard(
                      label: 'Roll',
                      value: '${sensor.rollDeg.toStringAsFixed(1)}°',
                      icon: Icons.screen_rotation,
                      color: AppTheme.emerald,
                    ),
                    _MetricCard(
                      label: 'Pitch',
                      value: '${sensor.pitchDeg.toStringAsFixed(1)}°',
                      icon: Icons.rotate_left,
                      color: AppTheme.amber,
                    ),
                  ],
                ),

                const SizedBox(height: 20),

                // ── Status info ─────────────────────────────────────────────
                _InfoCard(rows: [
                  ('Node ID',      sensor.nodeId),
                  ('Sampling',     '50 Hz'),
                  ('Transmission', 'Every 10 sec'),
                  ('Gateway',      isConnected ? 'CONNECTED' : ws.connectionState.name.toUpperCase()),
                  ('Battery',      '${sensor.battery.round()}%'),
                  ('Mode',         'MONITORING'),
                ]),

                // ── Latest alert ────────────────────────────────────────────
                if (alerts.latestAlert != null) ...[
                  const SizedBox(height: 20),
                  _AlertBanner(alert: alerts.latestAlert!),
                ],
              ],
            ),
          ),
        );
      },
    );
  }
}

// ── Metric Card ────────────────────────────────────────────────────────────────
class _MetricCard extends StatelessWidget {
  final String label, value;
  final IconData icon;
  final Color color;
  const _MetricCard({required this.label, required this.value,
      required this.icon, required this.color});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppTheme.bgGlass,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppTheme.borderColor),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Icon(icon, color: color.withOpacity(0.8), size: 18),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: const TextStyle(color: AppTheme.textMuted, fontSize: 11)),
              Text(value, style: TextStyle(
                color: color, fontSize: 15, fontWeight: FontWeight.w600,
                fontFamily: 'JetBrains Mono',
              )),
            ],
          ),
        ],
      ),
    );
  }
}

// ── Info Card ─────────────────────────────────────────────────────────────────
class _InfoCard extends StatelessWidget {
  final List<(String, String)> rows;
  const _InfoCard({required this.rows});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: AppTheme.bgGlass,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppTheme.borderColor),
      ),
      child: Column(
        children: rows.asMap().entries.map((e) {
          final last = e.key == rows.length - 1;
          return Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
            decoration: BoxDecoration(
              border: last ? null : const Border(
                bottom: BorderSide(color: AppTheme.borderColor),
              ),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                Text(e.value.$1, style: const TextStyle(color: AppTheme.textMuted, fontSize: 12)),
                Text(e.value.$2, style: const TextStyle(
                  color: AppTheme.textPrimary, fontSize: 12,
                  fontFamily: 'JetBrains Mono', fontWeight: FontWeight.w500,
                )),
              ],
            ),
          );
        }).toList(),
      ),
    );
  }
}

// ── Alert Banner ──────────────────────────────────────────────────────────────
class _AlertBanner extends StatelessWidget {
  final AlertPayload alert;
  const _AlertBanner({required this.alert});

  @override
  Widget build(BuildContext context) {
    final isPrimary = alert.alertType == 'PRIMARY';
    final color = AppTheme.riskColor(alert.riskLevel);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: color.withOpacity(0.08),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: color.withOpacity(0.4)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(children: [
            Text(isPrimary ? '🚨' : '⚠️', style: const TextStyle(fontSize: 18)),
            const SizedBox(width: 8),
            Text(
              isPrimary ? '${alert.riskLevel} RISK AT YOUR LOCATION' : 'NEARBY ZONE AFFECTED',
              style: TextStyle(color: color, fontWeight: FontWeight.w700, fontSize: 13),
            ),
          ]),
          const SizedBox(height: 8),
          Text(
            alert.explanation.isNotEmpty ? alert.explanation : alert.message,
            style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12, height: 1.5),
          ),
        ],
      ),
    );
  }
}
