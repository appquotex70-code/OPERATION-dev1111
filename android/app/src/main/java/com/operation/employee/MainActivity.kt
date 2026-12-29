package com.operation.employee

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.fadeIn
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.graphicsLayer
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.google.gson.JsonParseException
import com.operation.employee.data.ApiClient
import com.operation.employee.data.DutyState
import com.operation.employee.data.LoginRequest
import com.operation.employee.data.TokenStore
import com.operation.employee.tracking.DutyTrackingService
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import retrofit2.HttpException
import java.io.IOException

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    OperationApp()
                }
            }
        }
    }
}

@Composable
private fun OperationApp() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var employeeId by remember { mutableStateOf(TokenStore.employeeId(context)) }
    var onDuty by remember { mutableStateOf(DutyState.isOnDuty(context)) }
    var trackingHealthy by remember { mutableStateOf(false) }
    var overlayOn by remember { mutableStateOf(DutyState.isOverlayOn(context)) }
    var batteryPercent by remember { mutableStateOf(DutyState.batteryPercent(context)) }
    var networkType by remember { mutableStateOf(DutyState.networkType(context) ?: "—") }
    var gpsOn by remember { mutableStateOf(DutyState.isGpsOn(context)) }
    var dataOn by remember { mutableStateOf(DutyState.isDataOn(context)) }
    var lastUpdateSeconds by remember { mutableStateOf(-1L) }
    var feedback by remember { mutableStateOf<String?>(null) }
    var loginLoading by remember { mutableStateOf(false) }
    var waitingForOverlayPermission by remember { mutableStateOf(false) }

    LaunchedEffect(employeeId) {
        while (employeeId != null) {
            onDuty = DutyState.isOnDuty(context)
            val lastUpdate = DutyState.lastUpdate(context)
            batteryPercent = DutyState.batteryPercent(context)
            networkType = DutyState.networkType(context) ?: "—"
            gpsOn = DutyState.isGpsOn(context)
            dataOn = DutyState.isDataOn(context)
            lastUpdateSeconds = if (lastUpdate > 0) {
                ((System.currentTimeMillis() - lastUpdate) / 1000).coerceAtLeast(0)
            } else {
                -1L
            }
            val recent = lastUpdate > 0 &&
                System.currentTimeMillis() - lastUpdate <= 45_000
            trackingHealthy = onDuty &&
                DutyState.isGpsOn(context) &&
                DutyState.isDataOn(context) &&
                recent
            overlayOn = DutyState.isOverlayOn(context)
            delay(2_000)
        }
        onDuty = false
    }

    fun startDutyService() {
        ContextCompat.startForegroundService(
            context,
            Intent(context, DutyTrackingService::class.java)
                .setAction(DutyTrackingService.ACTION_START),
        )
        DutyState.setOnDuty(context, true)
        feedback = null
    }

    val backgroundLocationLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        startDutyService()
        if (!granted) {
            feedback = "ডিউটি tracking চালু হয়েছে; reboot-এর পর auto-resume করতে " +
                "Background Location permission লাগবে।"
        }
    }

    val trackingPermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) { permissions ->
        val notificationsGranted =
            Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
                permissions[Manifest.permission.POST_NOTIFICATIONS] == true ||
                ContextCompat.checkSelfPermission(
                    context,
                    Manifest.permission.POST_NOTIFICATIONS,
                ) == PackageManager.PERMISSION_GRANTED
        val fineGranted = permissions[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
            ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.ACCESS_FINE_LOCATION,
            ) == PackageManager.PERMISSION_GRANTED
        if (!notificationsGranted) {
            feedback = "Persistent duty notification দেখাতে Notification permission দিতে হবে।"
        } else if (fineGranted) {
            val backgroundGranted = Build.VERSION.SDK_INT < Build.VERSION_CODES.Q ||
                ContextCompat.checkSelfPermission(
                    context,
                    Manifest.permission.ACCESS_BACKGROUND_LOCATION,
                ) == PackageManager.PERMISSION_GRANTED
            if (backgroundGranted) {
                startDutyService()
            } else {
                backgroundLocationLauncher.launch(
                    Manifest.permission.ACCESS_BACKGROUND_LOCATION,
                )
            }
        } else {
            feedback = "ডিউটি চালু করতে Precise Location permission দিতে হবে।"
        }
    }

    val overlayPermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult(),
    ) {
        if (waitingForOverlayPermission && Settings.canDrawOverlays(context)) {
            DutyState.setOverlayOn(context, true)
            ContextCompat.startForegroundService(
                context,
                Intent(context, DutyTrackingService::class.java)
                    .setAction(DutyTrackingService.ACTION_OVERLAY_ON),
            )
            overlayOn = true
        } else if (waitingForOverlayPermission) {
            feedback = "Floating dot দেখাতে Overlay permission প্রয়োজন।"
        }
        waitingForOverlayPermission = false
    }

    if (employeeId == null) {
        LoginScreen(
            feedback = feedback,
            loading = loginLoading,
            onLogin = { id, pin ->
                scope.launch {
                    feedback = null
                    loginLoading = true
                    try {
                        val response = withContext(Dispatchers.IO) {
                            ApiClient.api.login(LoginRequest(id.trim(), pin))
                        }
                        val body = response.body()
                        val token = body?.accessToken
                        if (!response.isSuccessful || token.isNullOrBlank()) {
                            feedback = "Login ব্যর্থ (HTTP ${response.code()})। ID/PIN যাচাই করুন।"
                        } else {
                            val authenticatedId = body?.employeeId
                                ?.takeIf { it.isNotBlank() }
                                ?: id.trim()
                            TokenStore.save(context, token, authenticatedId)
                            employeeId = authenticatedId
                        }
                    } catch (error: IOException) {
                        feedback = "সার্ভারে সংযোগ হয়নি। API URL ও ইন্টারনেট যাচাই করুন।"
                    } catch (error: HttpException) {
                        feedback = "Login সার্ভার ত্রুটি (HTTP ${error.code()})।"
                    } catch (error: JsonParseException) {
                        feedback = "Login API-এর response format সঠিক নয়।"
                    } catch (error: IllegalArgumentException) {
                        feedback = "API URL কনফিগারেশন সঠিক নয়।"
                    } finally {
                        loginLoading = false
                    }
                }
            },
        )
    } else {
        HomeScreen(
            employeeId = employeeId.orEmpty(),
            onDuty = onDuty,
            trackingHealthy = trackingHealthy,
            overlayOn = overlayOn,
            batteryPercent = batteryPercent,
            networkType = networkType,
            gpsOn = gpsOn,
            dataOn = dataOn,
            lastUpdateSeconds = lastUpdateSeconds,
            feedback = feedback,
            onStartDuty = {
                val permissions = buildList {
                    add(Manifest.permission.ACCESS_FINE_LOCATION)
                    add(Manifest.permission.ACCESS_COARSE_LOCATION)
                    add(Manifest.permission.READ_PHONE_STATE)
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        add(Manifest.permission.POST_NOTIFICATIONS)
                    }
                }
                trackingPermissionLauncher.launch(permissions.toTypedArray())
            },
            onStopDuty = {
                context.startService(
                    Intent(context, DutyTrackingService::class.java)
                        .setAction(DutyTrackingService.ACTION_STOP),
                )
                DutyState.setOnDuty(context, false)
                DutyState.setOverlayOn(context, false)
                onDuty = false
                overlayOn = false
            },
            onToggleOverlay = {
                if (overlayOn) {
                    context.startService(
                        Intent(context, DutyTrackingService::class.java)
                            .setAction(DutyTrackingService.ACTION_OVERLAY_OFF),
                    )
                    DutyState.setOverlayOn(context, false)
                    overlayOn = false
                } else if (Settings.canDrawOverlays(context)) {
                    context.startService(
                        Intent(context, DutyTrackingService::class.java)
                            .setAction(DutyTrackingService.ACTION_OVERLAY_ON),
                    )
                    DutyState.setOverlayOn(context, true)
                    overlayOn = true
                } else {
                    waitingForOverlayPermission = true
                    overlayPermissionLauncher.launch(
                        Intent(
                            Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                            Uri.parse("package:${context.packageName}"),
                        ),
                    )
                }
            },
            onLogout = {
                if (onDuty) {
                    feedback = "Logout-এর আগে ডিউটি বন্ধ করুন।"
                } else {
                    TokenStore.clear(context)
                    employeeId = null
                    feedback = null
                }
            },
        )
    }
}

@Composable
private fun LoginScreen(
    feedback: String?,
    loading: Boolean,
    onLogin: (employeeId: String, pin: String) -> Unit,
) {
    var employeeId by remember { mutableStateOf("") }
    var pin by remember { mutableStateOf("") }

    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        AnimatedVisibility(
            visible = true,
            enter = fadeIn(tween(500)) + slideInVertically(tween(500)) { it / 12 },
        ) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState())
                    .padding(28.dp),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Box(
                    modifier = Modifier
                        .size(76.dp)
                        .background(MaterialTheme.colorScheme.primary, CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        "O",
                        color = MaterialTheme.colorScheme.onPrimary,
                        style = MaterialTheme.typography.headlineLarge,
                        fontWeight = FontWeight.Bold,
                    )
                }
                Spacer(Modifier.height(16.dp))
                Text(
                    "OPERATION",
                    style = MaterialTheme.typography.headlineMedium,
                    fontWeight = FontWeight.Bold,
                )
                Text(
                    "Employee Duty Tracking",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    style = MaterialTheme.typography.bodyMedium,
                )
                Spacer(Modifier.height(28.dp))
                OutlinedTextField(
                    value = employeeId,
                    onValueChange = { employeeId = it },
                    label = { Text("Employee ID") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                Spacer(Modifier.height(12.dp))
                OutlinedTextField(
                    value = pin,
                    onValueChange = { pin = it },
                    label = { Text("PIN") },
                    singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth(),
                )
                Spacer(Modifier.height(20.dp))
                Button(
                    enabled = !loading && employeeId.isNotBlank() && pin.isNotBlank(),
                    onClick = { onLogin(employeeId, pin) },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    if (loading) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(20.dp),
                            strokeWidth = 2.dp,
                            color = MaterialTheme.colorScheme.onPrimary,
                        )
                        Spacer(Modifier.size(10.dp))
                        Text("সংযোগ হচ্ছে...")
                    } else {
                        Text("নিরাপদে Login")
                    }
                }
                feedback?.let {
                    Spacer(Modifier.height(12.dp))
                    Text(
                        it,
                        color = MaterialTheme.colorScheme.error,
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }
    }
}

@Composable
private fun HomeScreen(
    employeeId: String,
    onDuty: Boolean,
    trackingHealthy: Boolean,
    overlayOn: Boolean,
    batteryPercent: Int,
    networkType: String,
    gpsOn: Boolean,
    dataOn: Boolean,
    lastUpdateSeconds: Long,
    feedback: String?,
    onStartDuty: () -> Unit,
    onStopDuty: () -> Unit,
    onToggleOverlay: () -> Unit,
    onLogout: () -> Unit,
) {
    var showConsent by remember { mutableStateOf(false) }
    val haptic = LocalHapticFeedback.current
    val targetDotColor = when {
        !onDuty -> Color.DarkGray
        !trackingHealthy -> Color.Red
        else -> Color(0xFF1BAA49)
    }
    val dotColor by animateColorAsState(
        targetValue = targetDotColor,
        animationSpec = tween(durationMillis = 650),
        label = "duty-status-color",
    )
    val statusText = when {
        !onDuty -> "OFF DUTY"
        !trackingHealthy -> "GPS / DATA OFF"
        else -> "ON DUTY"
    }
    val lastUpdateText = when {
        lastUpdateSeconds < 0 -> "এখনো নেই"
        lastUpdateSeconds < 60 -> "$lastUpdateSeconds sec আগে"
        else -> "${lastUpdateSeconds / 60} min আগে"
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("OPERATION", style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
        Text(employeeId, style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(2.dp))
        StatusPulse(onDuty = onDuty, color = dotColor)
        Text(
            statusText,
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.Bold,
            color = dotColor,
        )

        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TelemetryCard(
                    title = "🔋 চার্জ",
                    value = if (batteryPercent >= 0) "$batteryPercent%" else "—",
                    modifier = Modifier.weight(1f),
                )
                TelemetryCard(
                    title = "📶 নেটওয়ার্ক",
                    value = if (onDuty && !dataOn) "ডাটা OFF" else networkType,
                    modifier = Modifier.weight(1f),
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TelemetryCard(
                    title = "🛰 GPS",
                    value = if (gpsOn) "ON" else "OFF",
                    modifier = Modifier.weight(1f),
                )
                TelemetryCard(
                    title = "⏱ শেষ update",
                    value = lastUpdateText,
                    modifier = Modifier.weight(1f),
                )
            }
        }

        if (!onDuty) {
            Button(
                onClick = {
                    haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                    showConsent = true
                },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text("ডিউটি শুরু")
            }
        } else {
            Button(
                onClick = {
                    haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                    onStopDuty()
                },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text("ডিউটি বন্ধ")
            }
            OutlinedButton(
                onClick = {
                    haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                    onToggleOverlay()
                },
                modifier = Modifier.fillMaxWidth(),
            ) {
                Text(if (overlayOn) "Floating dot বন্ধ" else "Floating dot চালু")
            }
        }

        TextButton(onClick = onLogout, enabled = !onDuty) {
            Text("Logout")
        }
        feedback?.let {
            Spacer(Modifier.height(10.dp))
            Text(it, color = MaterialTheme.colorScheme.error)
        }
    }

    if (showConsent) {
        AlertDialog(
            onDismissRequest = { showConsent = false },
            title = { Text("ডিউটি ট্র্যাকিং সম্মতি") },
            text = {
                Text(
                    "আপনি ডিউটি শুরু করলে OPERATION প্রতি ৩০ সেকেন্ডে " +
                        "লোকেশন, ব্যাটারি এবং নেটওয়ার্ক/GPS অবস্থা সার্ভারে পাঠাবে। " +
                        "ইন্টারনেট না থাকলে ডিভাইসে রেখে সংযোগ এলে পাঠাবে। " +
                        "ডিউটি বন্ধ করলে tracking থামবে। ফোন restart-এর পর চালু রাখতে " +
                        "Android-এর Background Location অনুমতি লাগবে।",
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        showConsent = false
                        haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                        onStartDuty()
                    },
                ) {
                    Text("সম্মতি দিয়ে শুরু")
                }
            },
            dismissButton = {
                TextButton(onClick = { showConsent = false }) {
                    Text("এখন নয়")
                }
            },
        )
    }
}

@Composable
private fun StatusPulse(onDuty: Boolean, color: Color) {
    if (!onDuty) {
        Box(
            modifier = Modifier.size(160.dp),
            contentAlignment = Alignment.Center,
        ) {
            Box(
                modifier = Modifier
                    .size(108.dp)
                    .background(color, CircleShape),
            )
        }
        return
    }

    val transition = rememberInfiniteTransition(label = "duty-status-ripple")
    val pulse by transition.animateFloat(
        initialValue = 0.96f,
        targetValue = 1.04f,
        animationSpec = infiniteRepeatable(
            animation = tween(1100),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "duty-dot-pulse",
    )
    val ringScale by transition.animateFloat(
        initialValue = 0.78f,
        targetValue = 1.45f,
        animationSpec = infiniteRepeatable(animation = tween(1700)),
        label = "duty-ring-scale",
    )
    val ringAlpha by transition.animateFloat(
        initialValue = 0.5f,
        targetValue = 0f,
        animationSpec = infiniteRepeatable(animation = tween(1700)),
        label = "duty-ring-alpha",
    )

    Box(
        modifier = Modifier.size(160.dp),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier = Modifier
                .size(112.dp)
                .graphicsLayer {
                    scaleX = ringScale
                    scaleY = ringScale
                    alpha = ringAlpha
                }
                .border(2.dp, color, CircleShape),
        )
        Box(
            modifier = Modifier
                .size(108.dp)
                .graphicsLayer {
                    scaleX = pulse
                    scaleY = pulse
                }
                .background(color, CircleShape),
        )
    }
}

@Composable
private fun TelemetryCard(
    title: String,
    value: String,
    modifier: Modifier = Modifier,
) {
    Card(
        modifier = modifier,
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceVariant,
        ),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 10.dp),
        ) {
            Text(title, style = MaterialTheme.typography.labelMedium)
            Spacer(Modifier.height(4.dp))
            Text(
                value,
                style = MaterialTheme.typography.titleMedium,
                fontWeight = FontWeight.SemiBold,
            )
        }
    }
}
