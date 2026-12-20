package com.gitcode.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val Background = Color(0xFF101010)
private val SurfaceDark = Color(0xFF1B1B1B)
private val Accent = Color(0xFFFF8057)
private val TextPrimary = Color(0xFFF2F2E0)
private val TextMuted = Color(0xFF929292)

private data class ChatMessage(
    val content: String,
    val isUser: Boolean
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            GitCodeApp()
        }
    }
}

@Composable
fun GitCodeApp() {
    var prompt by remember { mutableStateOf("") }
    var isSending by remember { mutableStateOf(false) }
    val messages = remember { mutableStateListOf<ChatMessage>() }

    fun sendPrompt() {
        val request = prompt.trim()

        if (request.isEmpty() || isSending) return

        messages.add(ChatMessage(request, true))
        prompt = ""
        isSending = true

        ApiClient.sendMessage(request) { response, error ->
            if (response != null) {
                messages.add(ChatMessage(response, false))
            } else {
                messages.add(
                    ChatMessage(
                        "Connection error: ${error ?: "Unknown error"}",
                        false
                    )
                )
            }

            isSending = false
        }
    }

    MaterialTheme(
        colorScheme = darkColorScheme(
            background = Background,
            surface = SurfaceDark,
            primary = Accent
        )
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .background(Background)
                .padding(16.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    "GIT CODE",
                    color = TextPrimary,
                    fontSize = 19.sp,
                    fontWeight = FontWeight.Bold,
                    letterSpacing = 2.sp
                )

                Text(
                    "API CONNECTED",
                    color = Accent,
                    fontSize = 11.sp
                )
            }

            Spacer(Modifier.height(18.dp))

            if (messages.isEmpty()) {
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxWidth(),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center
                ) {
                    Text(
                        "Git Code",
                        color = TextPrimary,
                        fontSize = 30.sp,
                        fontWeight = FontWeight.SemiBold
                    )

                    Spacer(Modifier.height(10.dp))

                    Text(
                        "What are we building today?",
                        color = TextMuted,
                        fontSize = 15.sp
                    )
                }
            } else {
                LazyColumn(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    items(messages) { message ->
                        Column(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalAlignment = if (message.isUser) {
                                Alignment.End
                            } else {
                                Alignment.Start
                            }
                        ) {
                            Text(
                                if (message.isUser) "YOU" else "GIT CODE",
                                color = if (message.isUser) Accent else TextMuted,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Bold
                            )

                            Spacer(Modifier.height(4.dp))

                            Text(
                                message.content,
                                color = TextPrimary,
                                modifier = Modifier
                                    .widthIn(max = 320.dp)
                                    .background(
                                        if (message.isUser) {
                                            Color(0xFF30231F)
                                        } else {
                                            SurfaceDark
                                        },
                                        RoundedCornerShape(14.dp)
                                    )
                                    .padding(14.dp),
                                fontSize = 14.sp
                            )
                        }
                    }

                    if (isSending) {
                        item {
                            Text(
                                "Git Code is thinking...",
                                color = Accent,
                                fontSize = 12.sp
                            )
                        }
                    }
                }
            }

            Spacer(Modifier.height(12.dp))

            OutlinedTextField(
                value = prompt,
                onValueChange = { prompt = it },
                modifier = Modifier.fillMaxWidth(),
                placeholder = {
                    Text("Message Git Code...", color = TextMuted)
                },
                enabled = !isSending,
                shape = RoundedCornerShape(16.dp),
                keyboardOptions = KeyboardOptions(
                    imeAction = ImeAction.Send
                ),
                keyboardActions = KeyboardActions(
                    onSend = { sendPrompt() }
                ),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedTextColor = TextPrimary,
                    unfocusedTextColor = TextPrimary,
                    focusedBorderColor = Accent,
                    unfocusedBorderColor = Color(0xFF383838),
                    cursorColor = Accent
                )
            )

            Spacer(Modifier.height(10.dp))

            Button(
                onClick = { sendPrompt() },
                enabled = prompt.isNotBlank() && !isSending,
                modifier = Modifier.align(Alignment.End),
                colors = ButtonDefaults.buttonColors(
                    containerColor = Accent,
                    contentColor = Color.Black
                )
            ) {
                Text(if (isSending) "Sending..." else "Send")
            }
        }
    }
}
