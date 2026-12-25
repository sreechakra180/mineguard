// MineGuard — App Theme
// Dark cyberpunk-industrial design system

import 'package:flutter/material.dart';

class AppTheme {
  // ── Colors ────────────────────────────────────────────────────────────────
  static const cyan         = Color(0xFF00D4FF);
  static const cyanDim      = Color(0xFF0099BB);
  static const violet       = Color(0xFF7C3AED);
  static const emerald      = Color(0xFF10B981);
  static const amber        = Color(0xFFF59E0B);
  static const rose         = Color(0xFFF43F5E);

  static const bgVoid       = Color(0xFF040810);
  static const bgDeep       = Color(0xFF080E1A);
  static const bgMid        = Color(0xFF0C1424);
  static const bgSurface    = Color(0xFF111B2E);
  static const bgGlass      = Color(0x990F192D);

  static const textPrimary  = Color(0xFFE8F0FE);
  static const textSecondary= Color(0xFF8FA8C8);
  static const textMuted    = Color(0xFF4A6080);

  static const borderColor  = Color(0x1F00D4FF);
  static const borderBright = Color(0x5900D4FF);

  // Risk level colors
  static const riskNormal   = Color(0xFF10B981);
  static const riskWatch    = Color(0xFFF59E0B);
  static const riskElevated = Color(0xFFF97316);
  static const riskHigh     = Color(0xFFF43F5E);

  static Color riskColor(String level) {
    switch (level) {
      case 'WATCH':    return riskWatch;
      case 'ELEVATED': return riskElevated;
      case 'HIGH':     return riskHigh;
      default:         return riskNormal;
    }
  }

  // ── Typography ────────────────────────────────────────────────────────────
  static const _base = TextStyle(color: textPrimary, fontFamily: 'Inter');

  static final darkTheme = ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    scaffoldBackgroundColor: bgVoid,
    colorScheme: const ColorScheme.dark(
      primary:    cyan,
      secondary:  violet,
      surface:    bgSurface,
      error:      rose,
      onPrimary:  bgVoid,
      onSurface:  textPrimary,
    ),
    fontFamily: 'Inter',
    textTheme: TextTheme(
      displayLarge:  _base.copyWith(fontSize: 32, fontWeight: FontWeight.w700),
      displayMedium: _base.copyWith(fontSize: 24, fontWeight: FontWeight.w700),
      titleLarge:    _base.copyWith(fontSize: 18, fontWeight: FontWeight.w600),
      titleMedium:   _base.copyWith(fontSize: 15, fontWeight: FontWeight.w500),
      bodyLarge:     _base.copyWith(fontSize: 14),
      bodyMedium:    _base.copyWith(fontSize: 13, color: textSecondary),
      bodySmall:     _base.copyWith(fontSize: 11, color: textMuted),
      labelLarge:    _base.copyWith(fontSize: 12, fontWeight: FontWeight.w600, letterSpacing: 0.08),
    ),
    cardTheme: CardTheme(
      color: bgGlass,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: borderColor),
      ),
    ),
    appBarTheme: AppBarTheme(
      backgroundColor: bgDeep.withOpacity(0.95),
      elevation: 0,
      centerTitle: false,
      titleTextStyle: _base.copyWith(fontSize: 17, fontWeight: FontWeight.w600),
      iconTheme: const IconThemeData(color: textSecondary),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: bgMid,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: borderColor),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: borderColor),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: cyan, width: 1.5),
      ),
      hintStyle: const TextStyle(color: textMuted, fontSize: 13),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: cyan,
        foregroundColor: bgVoid,
        elevation: 0,
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        textStyle: _base.copyWith(fontSize: 14, fontWeight: FontWeight.w700),
      ),
    ),
    dividerColor: borderColor,
  );
}
