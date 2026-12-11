; ---- 100166B8 ----
?_2515:
    test esi, esi
    jnz ?_2516
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    ret
