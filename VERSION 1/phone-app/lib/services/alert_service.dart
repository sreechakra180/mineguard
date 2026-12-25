// MineGuard — Alert Service
// Receives alerts from backend via WebSocket.
// Shows real local notifications on both Android and iOS.

import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

class AlertService extends ChangeNotifier {
  AlertService._();
  static final instance = AlertService._();

  final FlutterLocalNotificationsPlugin _plugin = FlutterLocalNotificationsPlugin();
  final List<AlertPayload> _alerts = [];
  AlertPayload? _latestAlert;
  int _notifId = 0;

  List<AlertPayload> get alerts => List.unmodifiable(_alerts);
  AlertPayload? get latestAlert => _latestAlert;
  bool get hasActiveAlert => _latestAlert != null &&
      (_latestAlert!.riskLevel == 'HIGH' || _latestAlert!.riskLevel == 'ELEVATED');

  // ── Initialization ─────────────────────────────────────────────────────────
  Future<void> initialize() async {
    const androidSettings = AndroidInitializationSettings('@mipmap/ic_launcher');
    const iosSettings = DarwinInitializationSettings(
      requestAlertPermission: true,
      requestBadgePermission: true,
      requestSoundPermission: true,
    );
    const initSettings = InitializationSettings(
      android: androidSettings,
      iOS: iosSettings,
    );
    await _plugin.initialize(initSettings);
    await _requestPermissions();
  }

  Future<void> _requestPermissions() async {
    // Android 13+ requires explicit notification permission
    final android = _plugin.resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin>();
    await android?.requestNotificationsPermission();

    final ios = _plugin.resolvePlatformSpecificImplementation<
        IOSFlutterLocalNotificationsPlugin>();
    await ios?.requestPermissions(alert: true, badge: true, sound: true);
  }

  // ── Process incoming alert from WebSocket ──────────────────────────────────
  Future<void> processAlert(Map<String, dynamic> msg) async {
    final payload = AlertPayload.fromJson(msg);
    _alerts.insert(0, payload);
    if (_alerts.length > 50) _alerts.removeLast();
    _latestAlert = payload;
    notifyListeners();

    // Only show notification for WATCH and above
    if (payload.riskLevel == 'NORMAL') return;
    await _showNotification(payload);
  }

  Future<void> _showNotification(AlertPayload payload) async {
    final isPrimary = payload.alertType == 'PRIMARY';
    final icon = isPrimary ? '🚨' : '⚠️';
    final title = isPrimary
        ? '${icon} ${payload.riskLevel} RISK AT YOUR LOCATION'
        : '${icon} NEARBY ZONE AFFECTED';

    final body = payload.explanation.isNotEmpty
        ? payload.explanation.substring(0, payload.explanation.length.clamp(0, 150))
        : '${payload.eventType ?? 'Anomaly'} detected — Severity: ${payload.severity ?? 'Unknown'}';

    final androidDetails = AndroidNotificationDetails(
      'mineguard_alerts',
      'MineGuard Alerts',
      channelDescription: 'Real-time ground deformation alerts',
      importance: payload.riskLevel == 'HIGH' ? Importance.max : Importance.high,
      priority: payload.riskLevel == 'HIGH' ? Priority.max : Priority.high,
      ticker: 'MineGuard Alert',
      color: const Color(0xFFF43F5E),
      enableLights: true,
      ledColor: const Color(0xFFF43F5E),
      ledOnMs: 500,
      ledOffMs: 500,
      playSound: true,
      enableVibration: true,
      vibrationPattern: payload.riskLevel == 'HIGH'
          ? Int64List.fromList([0, 500, 200, 500, 200, 500])
          : Int64List.fromList([0, 300, 200, 300]),
      fullScreenIntent: payload.riskLevel == 'HIGH',
    );

    const iosDetails = DarwinNotificationDetails(
      presentAlert: true,
      presentBadge: true,
      presentSound: true,
    );

    final details = NotificationDetails(android: androidDetails, iOS: iosDetails);

    await _plugin.show(
      _notifId++,
      title,
      body,
      details,
      payload: json.encode(msg),
    );
  }

  void clearLatestAlert() {
    _latestAlert = null;
    notifyListeners();
  }

  Map<String, dynamic>? _lastMsg;
}

// ── Alert payload model ────────────────────────────────────────────────────────
class AlertPayload {
  final String alertId;
  final String riskLevel;
  final String alertType;          // PRIMARY | NEARBY
  final String? eventType;
  final String? severity;
  final double? confidence;
  final double? anomalyScore;
  final String? trend;
  final String explanation;
  final String message;
  final List<String> affectedNodes;
  final DateTime timestamp;

  const AlertPayload({
    required this.alertId,
    required this.riskLevel,
    required this.alertType,
    this.eventType,
    this.severity,
    this.confidence,
    this.anomalyScore,
    this.trend,
    required this.explanation,
    required this.message,
    required this.affectedNodes,
    required this.timestamp,
  });

  factory AlertPayload.fromJson(Map<String, dynamic> json) => AlertPayload(
    alertId:       json['alert_id']?.toString() ?? '',
    riskLevel:     json['risk_level']?.toString() ?? 'WATCH',
    alertType:     json['alert_type']?.toString() ?? 'NEARBY',
    eventType:     json['event_type']?.toString(),
    severity:      json['severity']?.toString(),
    confidence:    (json['confidence'] as num?)?.toDouble(),
    anomalyScore:  (json['anomaly_score'] as num?)?.toDouble(),
    trend:         json['trend']?.toString(),
    explanation:   json['explanation']?.toString() ?? '',
    message:       json['message']?.toString() ?? '',
    affectedNodes: (json['affected_nodes'] as List<dynamic>?)?.map((e) => e.toString()).toList() ?? [],
    timestamp:     DateTime.tryParse(json['timestamp']?.toString() ?? '') ?? DateTime.now(),
  );
}

// Needed for vibration pattern
import 'dart:typed_data';
import 'package:flutter/painting.dart' show Color;
