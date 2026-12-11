; ---- 10001000 ----
?_0001:
    push esi
    mov esi, dword [esp+0CH]
    push edi
    mov edi, dword [esp+0CH]
    mov ecx, edi
    and ecx, 0FFFFH
    shr edi, 16
    test esi, esi
    jnz ?_0002
    pop edi
    mov eax, 1
    pop esi
    ret
