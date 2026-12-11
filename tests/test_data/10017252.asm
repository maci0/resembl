; ---- 10017252 ----
?_2628:
    mov al, byte [esi]
    cmp al, bl
    jnz ?_2629
    pop esi
    mov eax, 4294967294
    pop ebx
    ret
