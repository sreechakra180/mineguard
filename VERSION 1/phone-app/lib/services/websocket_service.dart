// MineGuard — WebSocket Service
// Connects to laptop backend, sends feature packets, receives alerts

import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import 'package:web_socket_channel/status.dart' as ws_status;

import '../services/sensor_service.dart';

enum ConnectionState { disconnected, connecting, connected, error }

class WebSocketService extends ChangeNotifier {
  WebSocketChannel? _channel;
  ConnectionState _connectionState = ConnectionState.disconnected;
  String? _lastError;
  int _reconnectDelay = 2;
  Timer? _reconnectTimer;
  Timer? _pingTimer;

  String _serverUrl = 'ws://10.147.226.190:8080';  // Default — user sets this in setup
  String _nodeId = 'MG-01';

  // Callbacks
  Function(Map<String, dynamic>)? onAlert;
  Function(Map<String, dynamic>)? onAck;
  Function(Map<String, dynamic>)? onConfig;

  ConnectionState get connectionState => _connectionState;
  bool get isConnected => _connectionState == ConnectionState.connected;
  String? get lastError => _lastError;
  String get serverUrl => _serverUrl;
  String get nodeId => _nodeId;

  void configure(String serverUrl, String nodeId) {
    _serverUrl = serverUrl;
    _nodeId = nodeId;
    notifyListeners();
  }

  // ── Connect ────────────────────────────────────────────────────────────────
  Future<void> connect() async {
    if (_connectionState == ConnectionState.connected ||
        _connectionState == ConnectionState.connecting) return;

    _setState(ConnectionState.connecting);
    _lastError = null;

    try {
      final uri = Uri.parse('$_serverUrl/ws/node/$_nodeId');
      _channel = WebSocketChannel.connect(uri, protocols: const []);

      // Send registration
      _send({
        'type': 'register',
        'node_id': _nodeId,
        'platform': defaultTargetPlatform.name.toLowerCase(),
      });

      _channel!.stream.listen(
        _onMessage,
        onError: _onError,
        onDone: _onDisconnect,
        cancelOnError: false,
      );

      _setState(ConnectionState.connected);
      _reconnectDelay = 2;

      // Ping every 20s
      _pingTimer?.cancel();
      _pingTimer = Timer.periodic(const Duration(seconds: 20), (_) {
        if (isConnected) {
          _send({'type': 'ping', 'battery': 85.0}); // Replace with real battery
        }
      });

    } catch (e) {
      _lastError = e.toString();
      _setState(ConnectionState.error);
      _scheduleReconnect();
    }
  }

  // ── Send feature packet ────────────────────────────────────────────────────
  void sendFeaturePacket(FeaturePacket packet) {
    if (!isConnected) return;
    _send(packet.toJson());
  }

  // ── Receive messages ───────────────────────────────────────────────────────
  void _onMessage(dynamic raw) {
    try {
      final msg = json.decode(raw as String) as Map<String, dynamic>;
      final type = msg['type'] as String? ?? '';

      switch (type) {
        case 'alert':
          onAlert?.call(msg);
          break;
        case 'ack':
          onAck?.call(msg);
          break;
        case 'config':
          onConfig?.call(msg);
          break;
        case 'pong':
          break; // Keepalive OK
        default:
          break;
      }
    } catch (_) {}
  }

  void _onError(Object error) {
    _lastError = error.toString();
    _setState(ConnectionState.error);
    _scheduleReconnect();
  }

  void _onDisconnect() {
    _setState(ConnectionState.disconnected);
    _pingTimer?.cancel();
    _scheduleReconnect();
  }

  void _scheduleReconnect() {
    _reconnectTimer?.cancel();
    _reconnectTimer = Timer(Duration(seconds: _reconnectDelay), () {
      _reconnectDelay = (_reconnectDelay * 2).clamp(2, 30);
      connect();
    });
  }

  void disconnect() {
    _reconnectTimer?.cancel();
    _pingTimer?.cancel();
    _channel?.sink.close(ws_status.goingAway);
    _setState(ConnectionState.disconnected);
  }

  void _send(Map<String, dynamic> payload) {
    try {
      _channel?.sink.add(json.encode(payload));
    } catch (_) {}
  }

  void _setState(ConnectionState s) {
    _connectionState = s;
    notifyListeners();
  }

  @override
  void dispose() {
    disconnect();
    super.dispose();
  }
}
