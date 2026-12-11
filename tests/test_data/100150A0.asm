; ---- 100150A0 ----
?_2331:
    push ebx
    push ebp
    mov ebp, dword [esp+18H]
    push esi
    push edi
    push ebp
    call ?_2310
    mov edi, dword [esp+18H]
    add esp, 4
    test edi, edi
    mov dword [esp+20H], eax
    jnz ?_2332
    push 1
    push ?_5371
    push 131
    push ?_5370
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
