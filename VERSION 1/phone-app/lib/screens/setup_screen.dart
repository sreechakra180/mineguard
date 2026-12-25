// MineGuard — Setup Screen
// First-run configuration: server URL, node ID, mode selection

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../services/websocket_service.dart';
import '../services/sensor_service.dart';
import '../theme/app_theme.dart';

class SetupScreen extends StatefulWidget {
  const SetupScreen({super.key});

  @override
  State<SetupScreen> createState() => _SetupScreenState();
}

class _SetupScreenState extends State<SetupScreen> {
  final _urlCtrl = TextEditingController(text: 'ws://10.147.226.190:8080');
  final _nodeCtrl = TextEditingController(text: 'MG-01');
  bool _loading = false;

  static const _nodeIds = ['MG-01', 'MG-02', 'MG-03', 'MG-04',
                            'MG-05', 'MG-06', 'MG-07', 'MG-08', 'MG-09'];

  @override
  void initState() {
    super.initState();
    _loadPrefs();
  }

  Future<void> _loadPrefs() async {
    final prefs = await SharedPreferences.getInstance();
    final url    = prefs.getString('server_url');
    final nodeId = prefs.getString('node_id');
    if (url != null) _urlCtrl.text = url;
    if (nodeId != null) _nodeCtrl.text = nodeId;
  }

  Future<void> _savePrefs() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('server_url', _urlCtrl.text.trim());
    await prefs.setString('node_id', _nodeCtrl.text.trim());
  }

  void _enterMode(BuildContext ctx, String route) async {
    setState(() => _loading = true);
    await _savePrefs();

    final ws = ctx.read<WebSocketService>();
    final sensor = ctx.read<SensorService>();

    ws.configure(_urlCtrl.text.trim(), _nodeCtrl.text.trim());
    sensor.nodeId = _nodeCtrl.text.trim();

    if (!mounted) return;
    Navigator.of(ctx).pushReplacementNamed(route);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.bgVoid,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(28),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SizedBox(height: 40),
              // Brand
              Row(
                children: [
                  Container(
                    width: 48, height: 48,
                    decoration: BoxDecoration(
                      gradient: const LinearGradient(
                        colors: [AppTheme.cyan, AppTheme.violet],
                        begin: Alignment.topLeft, end: Alignment.bottomRight,
                      ),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: const Icon(Icons.sensors, color: Colors.white, size: 26),
                  ),
                  const SizedBox(width: 16),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('MineGuard', style: Theme.of(context).textTheme.displayMedium!
                          .copyWith(
                            background: Paint()
                              ..shader = const LinearGradient(
                                colors: [AppTheme.cyan, AppTheme.violet],
                              ).createShader(const Rect.fromLTWH(0, 0, 200, 30)),
                          )),
                      Text('Ground Deformation Intelligence',
                          style: Theme.of(context).textTheme.bodySmall),
                    ],
                  ),
                ],
              ),

              const SizedBox(height: 48),

              _sectionLabel(context, 'SERVER'),
              const SizedBox(height: 8),
              TextField(
                controller: _urlCtrl,
                style: const TextStyle(fontFamily: 'JetBrains Mono',
                    fontSize: 13, color: AppTheme.textPrimary),
                decoration: const InputDecoration(
                  hintText: 'ws://192.168.x.x:8080',
                  prefixIcon: Icon(Icons.wifi, color: AppTheme.textMuted, size: 18),
                ),
              ),
              const SizedBox(height: 6),
              Text(
                "Your laptop's local IP — same Wi-Fi network required",
                style: Theme.of(context).textTheme.bodySmall,
              ),

              const SizedBox(height: 28),

              _sectionLabel(context, 'NODE ID'),
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                value: _nodeIds.contains(_nodeCtrl.text) ? _nodeCtrl.text : _nodeIds[0],
                dropdownColor: AppTheme.bgMid,
                decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.phone_android, color: AppTheme.textMuted, size: 18),
                ),
                style: const TextStyle(fontFamily: 'JetBrains Mono',
                    fontSize: 13, color: AppTheme.textPrimary),
                items: _nodeIds.map((id) => DropdownMenuItem(
                  value: id,
                  child: Text(id),
                )).toList(),
                onChanged: (v) {
                  if (v != null) _nodeCtrl.text = v;
                },
              ),
              const SizedBox(height: 6),
              Text('Each phone must have a unique node ID',
                  style: Theme.of(context).textTheme.bodySmall),

              const SizedBox(height: 48),

              _sectionLabel(context, 'SELECT MODE'),
              const SizedBox(height: 16),

              // Sensor Node Mode
              _ModeCard(
                icon: Icons.sensors,
                title: 'Sensor Node',
                subtitle: 'Deployment mode — continuously samples and transmits sensor data to the gateway.',
                gradient: const LinearGradient(
                  colors: [Color(0xFF0099BB), Color(0xFF004466)],
                  begin: Alignment.topLeft, end: Alignment.bottomRight,
                ),
                onTap: _loading ? null : () => _enterMode(context, '/node'),
              ),

              const SizedBox(height: 14),

              // Lab Mode
              _ModeCard(
                icon: Icons.science,
                title: 'Lab Controller',
                subtitle: 'Experiment mode — inject controlled events and record ground truth locally.',
                gradient: const LinearGradient(
                  colors: [Color(0xFF5b21b6), Color(0xFF2d1060)],
                  begin: Alignment.topLeft, end: Alignment.bottomRight,
                ),
                onTap: _loading ? null : () => _enterMode(context, '/lab'),
              ),

              const SizedBox(height: 32),
              if (_loading)
                const Center(child: CircularProgressIndicator(color: AppTheme.cyan)),
            ],
          ),
        ),
      ),
    );
  }

  Widget _sectionLabel(BuildContext ctx, String label) => Text(
    label,
    style: Theme.of(ctx).textTheme.bodySmall!.copyWith(
      letterSpacing: 0.1, fontWeight: FontWeight.w600,
    ),
  );
}

class _ModeCard extends StatelessWidget {
  final IconData icon;
  final String title, subtitle;
  final LinearGradient gradient;
  final VoidCallback? onTap;

  const _ModeCard({
    required this.icon, required this.title, required this.subtitle,
    required this.gradient, this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(16),
        child: Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: AppTheme.borderColor),
            gradient: LinearGradient(
              colors: gradient.colors.map((c) => c.withOpacity(0.35)).toList(),
              begin: gradient.begin, end: gradient.end,
            ),
          ),
          child: Row(
            children: [
              Container(
                width: 48, height: 48,
                decoration: BoxDecoration(
                  gradient: gradient,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(icon, color: Colors.white, size: 24),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: Theme.of(context).textTheme.titleMedium),
                    const SizedBox(height: 4),
                    Text(subtitle, style: Theme.of(context).textTheme.bodyMedium),
                  ],
                ),
              ),
              const Icon(Icons.arrow_forward_ios_rounded,
                  size: 14, color: AppTheme.textMuted),
            ],
          ),
        ),
      ),
    );
  }
}
