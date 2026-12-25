// MineGuard Mobile — App Entry Point
// Handles mode selection: Sensor Node (deployment) vs Lab Controller (experiment)

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import 'services/sensor_service.dart';
import 'services/websocket_service.dart';
import 'services/alert_service.dart';
import 'screens/node_screen.dart';
import 'screens/lab_screen.dart';
import 'screens/setup_screen.dart';
import 'theme/app_theme.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  // Force portrait orientation
  await SystemChrome.setPreferredOrientations([
    DeviceOrientation.portraitUp,
    DeviceOrientation.portraitDown,
  ]);

  // Initialize alert service (local notifications)
  await AlertService.instance.initialize();

  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => SensorService()),
        ChangeNotifierProvider(create: (_) => WebSocketService()),
        ChangeNotifierProvider(create: (_) => AlertService.instance),
      ],
      child: const MineGuardApp(),
    ),
  );
}

class MineGuardApp extends StatelessWidget {
  const MineGuardApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'MineGuard',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.darkTheme,
      home: const SetupScreen(),
      routes: {
        '/node': (_) => const NodeScreen(),
        '/lab':  (_) => const LabScreen(),
      },
    );
  }
}
