package com.gitcode.app

import android.os.Handler
import android.os.Looper
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

object ApiClient {
    private const val BASE_URL = "http://127.0.0.1:8765"

    fun sendMessage(
        prompt: String,
        onResult: (String?, String?) -> Unit
    ) {
        Thread {
            var connection: HttpURLConnection? = null

            try {
                connection = URL("$BASE_URL/tasks").openConnection()
                    as HttpURLConnection

                connection.requestMethod = "POST"
                connection.connectTimeout = 10000
                connection.readTimeout = 60000
                connection.doOutput = true
                connection.setRequestProperty(
                    "Content-Type",
                    "application/json; charset=utf-8"
                )

                val payload = JSONObject()
                    .put("request", prompt)
                    .toString()

                connection.outputStream.use {
                    it.write(payload.toByteArray(Charsets.UTF_8))
                }

                val status = connection.responseCode
                val stream = if (status in 200..299) {
                    connection.inputStream
                } else {
                    connection.errorStream
                }

                val body = stream?.bufferedReader()?.use {
                    it.readText()
                } ?: ""

                if (status !in 200..299) {
                    throw Exception(
                        JSONObject(body).optString(
                            "error",
                            "Server returned HTTP $status"
                        )
                    )
                }

                val root = JSONObject(body)
                val task = root.optJSONObject("task")
                    ?: throw Exception("Missing task in API response")

                val response = task.optJSONObject("response")
                    ?: throw Exception("Missing response from model")

                val content = response.optString("content", "")

                if (content.isBlank()) {
                    throw Exception("The model returned an empty response")
                }

                Handler(Looper.getMainLooper()).post {
                    onResult(content, null)
                }

            } catch (e: Exception) {
                Handler(Looper.getMainLooper()).post {
                    onResult(null, e.message ?: "Connection failed")
                }
            } finally {
                connection?.disconnect()
            }
        }.start()
    }
}
