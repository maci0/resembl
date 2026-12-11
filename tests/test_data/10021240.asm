; ---- 10021240 ----
?_4392:
    mov edx, dword [esp+0CH]
    mov ecx, dword [esp+4H]
    test edx, edx
    jz ?_4397
    xor eax, eax
    mov al, byte [esp+8H]
    push edi
    mov edi, ecx
    cmp edx, 4
    jc ?_4395
    neg ecx
    and ecx, 03H
    jz ?_4394
    sub edx, ecx
?_4393: mov byte [edi], al
    inc edi
    dec ecx
    jnz ?_4393
?_4394: mov ecx, eax
    shl eax, 8
    add eax, ecx
    mov ecx, eax
    shl eax, 16
    add eax, ecx
    mov ecx, edx
    and edx, 03H
    shr ecx, 2
    jz ?_4395
    rep stosd
    test edx, edx
    jz ?_4396
?_4395: mov byte [edi], al
    inc edi
    dec edx
    jnz ?_4395
?_4396: mov eax, dword [esp+8H]
    pop edi
    ret
