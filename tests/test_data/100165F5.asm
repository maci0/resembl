; ---- 100165F5 ----
?_2504:
    mov eax, dword [esp+18H]
    xor edi, edi
?_2505: xor ecx, ecx
    mov cx, word [esi]
    cmp ecx, eax
    jz ?_2506
    mov ebx, esi
    mov esi, dword [esi+3FH]
    inc edi
    test esi, esi
    jnz ?_2505
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    ret
