package io.evalgate.common;

import java.io.IOException;
import java.util.UUID;

import jakarta.servlet.*;
import jakarta.servlet.http.*;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.dao.TransientDataAccessException;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.ServletRequestBindingException;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.filter.OncePerRequestFilter;
import org.springframework.beans.TypeMismatchException;

@RestControllerAdvice
class ApiErrors extends OncePerRequestFilter {
    static final String TRACE = "X-Trace-Id";

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response,
                                    FilterChain chain) throws IOException, ServletException {
        String trace = UUID.randomUUID().toString().replace("-", "");
        String incoming = request.getHeader(TRACE);
        if (request.getRequestURI().startsWith("/internal/") && incoming != null && incoming.matches("[a-f0-9]{32}"))
            trace = incoming;
        response.setHeader(TRACE, trace);
        request.setAttribute(TRACE, trace);
        if (request.getMethod().equals("POST") || request.getMethod().equals("PUT")) {
            long size = request.getContentLengthLong();
            if (size < 0 || size > 1048576) {
                response.setStatus(size < 0 ? 411 : 413);
                return;
            }
        }
        chain.doFilter(request, response);
    }

    record Error(String code, String message, String traceId, boolean retryable) {}

    @ExceptionHandler({Problem.class, HttpMessageNotReadableException.class, ServletRequestBindingException.class,
            TypeMismatchException.class, org.springframework.validation.BindException.class, DuplicateKeyException.class, TransientDataAccessException.class})
    ResponseEntity<Error> handle(Exception exception, HttpServletRequest request) {
        Problem error = switch (exception) {
            case Problem p -> p;
            case DuplicateKeyException ignored -> new Problem(409, "ALREADY_EXISTS", "标识或版本重复");
            case TransientDataAccessException ignored -> new Problem(503, "TEMPORARILY_UNAVAILABLE", "请稍后重试");
            default -> Problem.invalid();
        };
        return ResponseEntity.status(error.status).body(new Error(error.code, error.getMessage(),
                (String) request.getAttribute(TRACE), error.status == 503));
    }
}
