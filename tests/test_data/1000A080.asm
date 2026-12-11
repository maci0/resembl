; ---- 1000A080 ----
?_1050:
    mov eax, dword [?_5759]
    sub esp, 280
    cmp eax, -1
    push ebx
    push ebp
    push esi
    jnz ?_1051
    pop esi
    pop ebp
    or eax, 0FFFFFFFFH
    pop ebx
    add esp, 280
    ret
