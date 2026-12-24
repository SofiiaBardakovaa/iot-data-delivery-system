package ua.nure.iotmule.core

import java.io.EOFException
import java.io.IOException
import java.net.ConnectException
import java.net.NoRouteToHostException
import java.net.ProtocolException
import java.net.SocketException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import javax.net.ssl.SSLException

/** Text for the user. Exceptions created by this application already carry one; the platform ones do not. */
fun userMessage(failure: Throwable): String = when (failure) {
    is ApiException ->
        if (failure.code >= 500) "The server is temporarily unavailable (code ${failure.code}). Try again later."
        else failure.message ?: "The server refused the request (code ${failure.code})."
    is UnknownHostException -> "The server address was not found. Check the address and the network."
    is SocketTimeoutException -> "The server is not responding. Check that it is running and that the phone is in the same network."
    is ConnectException, is NoRouteToHostException -> "Could not connect to the server. Check the address, the port and the network."
    is SSLException -> "A secure connection to the server could not be established. Check whether the address needs http or https."
    is SocketException, is ProtocolException, is EOFException -> "The connection to the server was interrupted. Try again."
    is SecurityException -> "The required permission has not been granted."
    is IOException -> failure.message ?: "Data exchange failed. Try again."
    else -> "Something went wrong. Try again."
}
