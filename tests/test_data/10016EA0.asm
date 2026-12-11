; ---- 10016EA0 ----
?_2579:
    sub esp, 8
    lea eax, [esp+4H]
    lea ecx, [esp+0CH]
    lea edx, [esp]
    push ebx
    mov ebx, dword [esp+10H]
    push edi
    push ebx
    push eax
    push ecx
    push edx
    call ?_2425
    add esp, 16
    test eax, eax
    jnz ?_2581
    push 1
    push ?_5426
    push 3676
    push ?_5397
    call ?_0267
    add esp, 16
?_2580: pop edi
    xor eax, eax
    pop ebx
    add esp, 8
    ret
