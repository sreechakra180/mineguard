// MineGuard — Lab Controller Screen (MODE 2: Experiment)
// Select event type + severity + zone → START EXPERIMENT
// Ground truth saved locally ONLY — never transmitted to backend.

import 'dart:convert';
import 'dart:io';
import 'package:flutter/material.dart';
import 'package:path_provider/path_provider.dart';
import 'package:uuid/uuid.dart';
import 'package:intl/intl.dart';

import '../theme/app_theme.dart';

class LabScreen extends StatefulWidget {
  const LabScreen({super.key});

  @override
  State<LabScreen> createState() => _LabScreenState();
}

class _LabScreenState extends State<LabScreen> {
  static const _eventTypes = [
    ('Surface Shake',         'SHAKE',       Icons.vibration),
    ('Surface Movement',      'MOVEMENT',    Icons.open_with),
    ('Progressive Subsidence','PROGRESSIVE', Icons.trending_down),
    ('Relative Separation',   'SEPARATION',  Icons.compare_arrows),
    ('Sensor Fault',          'SENSOR_FAULT',Icons.error_outline),
  ];

  static const _severities = [
    ('Small',      'SMALL',      0),
    ('Medium',     'MEDIUM',     1),
    ('Large',      'LARGE',      2),
    ('Very Large', 'VERY_LARGE', 3),
  ];

  static const _zones = ['A', 'B', 'C'];

  String _selectedEvent = 'SHAKE';
  String _selectedSeverity = 'MEDIUM';
  String _selectedZone = 'A';
  bool _running = false;
  String? _lastExpId;
  List<Map<String, dynamic>> _history = [];

  // Duration bands per severity (seconds) — randomized within band
  static const _durationBands = {
    'SMALL':      (5, 20),
    'MEDIUM':     (10, 40),
    'LARGE':      (15, 60),
    'VERY_LARGE': (20, 90),
  };

  int _randomDuration() {
    final band = _durationBands[_selectedSeverity]!;
    final r = band.$1 + (DateTime.now().millisecondsSinceEpoch % (band.$2 - band.$1));
    return r;
  }

  Future<void> _startExperiment() async {
    if (_running) return;
    setState(() => _running = true);

    final expId = const Uuid().v4().substring(0, 8).toUpperCase();
    final duration = _randomDuration();
    final startTime = DateTime.now();

    final groundTruth = {
      'experiment_id':  expId,
      'event_type':     _selectedEvent,
      'severity':       _selectedSeverity,
      'zone':           _selectedZone,
      'duration_sec':   duration,
      'start_time':     startTime.toIso8601String(),
      'end_time':       startTime.add(Duration(seconds: duration)).toIso8601String(),
      'note':           'GROUND_TRUTH — NEVER TRANSMITTED TO BACKEND',
    };

    // Save to local file — NEVER sent over network
    await _saveGroundTruth(expId, groundTruth);

    setState(() {
      _running = false;
      _lastExpId = expId;
      _history.insert(0, {
        ...groundTruth,
        'duration_display': '${duration}s',
        'timestamp_display': DateFormat('HH:mm:ss').format(startTime),
      });
      if (_history.length > 20) _history.removeLast();
    });

    if (!mounted) return;
    _showSuccess(expId, duration);
  }

  Future<void> _saveGroundTruth(String expId, Map<String, dynamic> data) async {
    final dir = await getApplicationDocumentsDirectory();
    final gtDir = Directory('${dir.path}/ground_truth');
    await gtDir.create(recursive: true);
    final file = File('${gtDir.path}/EXP_$expId.json');
    await file.writeAsString(const JsonEncoder.withIndent('  ').convert(data));
  }

  void _showSuccess(String expId, int duration) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Row(children: [
          const Icon(Icons.check_circle_outline, color: AppTheme.emerald),
          const SizedBox(width: 12),
          Text('EXP-$expId recorded ($duration sec). Ground truth saved locally.'),
        ]),
        backgroundColor: AppTheme.bgSurface,
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppTheme.bgVoid,
      appBar: AppBar(
        title: const Text('Lab Controller'),
        backgroundColor: AppTheme.bgDeep,
        leading: IconButton(
          icon: const Icon(Icons.arrow_back_ios_new_rounded, size: 18),
          onPressed: () => Navigator.of(context).pushReplacementNamed('/'),
        ),
        actions: [
          Container(
            margin: const EdgeInsets.only(right: 16),
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(
              color: AppTheme.violet.withOpacity(0.2),
              borderRadius: BorderRadius.circular(6),
              border: Border.all(color: AppTheme.violet.withOpacity(0.4)),
            ),
            child: const Text('LAB MODE',
                style: TextStyle(color: AppTheme.violet, fontSize: 10,
                    fontWeight: FontWeight.w700, letterSpacing: 0.08)),
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // ── WARNING banner ──────────────────────────────────────────────
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppTheme.amber.withOpacity(0.08),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: AppTheme.amber.withOpacity(0.3)),
              ),
              child: const Row(
                children: [
                  Icon(Icons.lock_outline, color: AppTheme.amber, size: 16),
                  SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      'Ground truth is stored ONLY on this device. It is never transmitted to the backend.',
                      style: TextStyle(color: AppTheme.amber, fontSize: 11, height: 1.4),
                    ),
                  ),
                ],
              ),
            ),

            const SizedBox(height: 28),

            // ── Event Type ──────────────────────────────────────────────────
            _sectionLabel('EVENT TYPE'),
            const SizedBox(height: 10),
            ..._eventTypes.map((e) => _SelectTile(
              icon: e.$3, label: e.$1, value: e.$2,
              selected: _selectedEvent == e.$2,
              color: AppTheme.cyan,
              onTap: () => setState(() => _selectedEvent = e.$2),
            )),

            const SizedBox(height: 24),

            // ── Severity ────────────────────────────────────────────────────
            _sectionLabel('SEVERITY'),
            const SizedBox(height: 10),
            Row(
              children: _severities.map((s) => Expanded(
                child: Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: _SeverityChip(
                    label: s.$1, value: s.$2, level: s.$3,
                    selected: _selectedSeverity == s.$2,
                    onTap: () => setState(() => _selectedSeverity = s.$2),
                  ),
                ),
              )).toList(),
            ),

            const SizedBox(height: 24),

            // ── Zone ────────────────────────────────────────────────────────
            _sectionLabel('AFFECTED ZONE'),
            const SizedBox(height: 10),
            Row(
              children: _zones.map((z) => Expanded(
                child: Padding(
                  padding: const EdgeInsets.only(right: 8),
                  child: GestureDetector(
                    onTap: () => setState(() => _selectedZone = z),
                    child: Container(
                      padding: const EdgeInsets.symmetric(vertical: 14),
                      decoration: BoxDecoration(
                        color: _selectedZone == z
                            ? AppTheme.violet.withOpacity(0.2)
                            : AppTheme.bgGlass,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(
                          color: _selectedZone == z
                              ? AppTheme.violet.withOpacity(0.6)
                              : AppTheme.borderColor,
                        ),
                      ),
                      child: Column(
                        children: [
                          Text('Zone', style: TextStyle(
                            color: _selectedZone == z ? AppTheme.violet : AppTheme.textMuted,
                            fontSize: 10,
                          )),
                          Text(z, style: TextStyle(
                            color: _selectedZone == z ? AppTheme.violet : AppTheme.textSecondary,
                            fontWeight: FontWeight.w700, fontSize: 20,
                          )),
                        ],
                      ),
                    ),
                  ),
                ),
              )).toList(),
            ),

            const SizedBox(height: 12),

            // Duration info
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
              decoration: BoxDecoration(
                color: AppTheme.bgMid,
                borderRadius: BorderRadius.circular(8),
              ),
              child: Row(
                children: [
                  const Icon(Icons.timer_outlined, color: AppTheme.textMuted, size: 16),
                  const SizedBox(width: 8),
                  Text(
                    'Duration: RANDOM (${_durationBands[_selectedSeverity]!.$1}–'
                    '${_durationBands[_selectedSeverity]!.$2}s)',
                    style: const TextStyle(color: AppTheme.textSecondary, fontSize: 12),
                  ),
                ],
              ),
            ),

            const SizedBox(height: 28),

            // ── Start button ────────────────────────────────────────────────
            SizedBox(
              width: double.infinity,
              child: ElevatedButton(
                onPressed: _running ? null : _startExperiment,
                style: ElevatedButton.styleFrom(
                  padding: const EdgeInsets.symmetric(vertical: 18),
                  backgroundColor: AppTheme.violet,
                  foregroundColor: Colors.white,
                  disabledBackgroundColor: AppTheme.bgMid,
                ),
                child: _running
                    ? const SizedBox(height: 20, width: 20,
                        child: CircularProgressIndicator(color: AppTheme.violet, strokeWidth: 2))
                    : const Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(Icons.play_arrow_rounded, size: 22),
                          SizedBox(width: 8),
                          Text('START EXPERIMENT', style: TextStyle(
                            fontSize: 15, fontWeight: FontWeight.w800, letterSpacing: 0.06,
                          )),
                        ],
                      ),
              ),
            ),

            // ── History ─────────────────────────────────────────────────────
            if (_history.isNotEmpty) ...[
              const SizedBox(height: 32),
              _sectionLabel('RECENT EXPERIMENTS'),
              const SizedBox(height: 10),
              ..._history.take(5).map((exp) => Container(
                margin: const EdgeInsets.only(bottom: 8),
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: AppTheme.bgGlass,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: AppTheme.borderColor),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('EXP-${exp['experiment_id']}',
                              style: const TextStyle(fontFamily: 'JetBrains Mono',
                                  fontSize: 11, color: AppTheme.cyan, fontWeight: FontWeight.w600)),
                          const SizedBox(height: 2),
                          Text('${exp['event_type']} · ${exp['severity']} · Zone ${exp['zone']}',
                              style: const TextStyle(color: AppTheme.textSecondary, fontSize: 11)),
                        ],
                      ),
                    ),
                    Text(exp['timestamp_display'],
                        style: const TextStyle(fontFamily: 'JetBrains Mono',
                            color: AppTheme.textMuted, fontSize: 10)),
                  ],
                ),
              )),
            ],

            const SizedBox(height: 40),
          ],
        ),
      ),
    );
  }

  Widget _sectionLabel(String label) => Text(
    label,
    style: const TextStyle(color: AppTheme.textMuted, fontSize: 11,
        fontWeight: FontWeight.w600, letterSpacing: 0.08),
  );
}

class _SelectTile extends StatelessWidget {
  final IconData icon;
  final String label, value;
  final bool selected;
  final Color color;
  final VoidCallback onTap;

  const _SelectTile({required this.icon, required this.label, required this.value,
      required this.selected, required this.color, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        margin: const EdgeInsets.only(bottom: 8),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        decoration: BoxDecoration(
          color: selected ? color.withOpacity(0.12) : AppTheme.bgGlass,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(
            color: selected ? color.withOpacity(0.5) : AppTheme.borderColor,
          ),
        ),
        child: Row(
          children: [
            Icon(icon, color: selected ? color : AppTheme.textMuted, size: 18),
            const SizedBox(width: 12),
            Text(label, style: TextStyle(
              color: selected ? color : AppTheme.textSecondary,
              fontWeight: selected ? FontWeight.w600 : FontWeight.w400,
              fontSize: 13,
            )),
            const Spacer(),
            if (selected) Icon(Icons.check_circle_rounded, color: color, size: 16),
          ],
        ),
      ),
    );
  }
}

class _SeverityChip extends StatelessWidget {
  final String label, value;
  final int level;
  final bool selected;
  final VoidCallback onTap;

  const _SeverityChip({required this.label, required this.value,
      required this.level, required this.selected, required this.onTap});

  static const _colors = [AppTheme.emerald, AppTheme.amber, AppTheme.riskElevated, AppTheme.riskHigh];

  @override
  Widget build(BuildContext context) {
    final color = _colors[level];
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 10),
        decoration: BoxDecoration(
          color: selected ? color.withOpacity(0.15) : AppTheme.bgGlass,
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: selected ? color.withOpacity(0.6) : AppTheme.borderColor,
          ),
        ),
        child: Text(label,
          textAlign: TextAlign.center,
          style: TextStyle(
            color: selected ? color : AppTheme.textMuted,
            fontSize: 11, fontWeight: FontWeight.w600,
          ),
        ),
      ),
    );
  }
}
