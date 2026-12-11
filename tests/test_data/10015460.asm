; ---- 10015460 ----
?_2363:
    push esi
    mov esi, dword [esp+8H]
    xor edx, edx
    push edi
    mov dl, byte [esi]
    mov edi, dword [?_5668]
    add edi, edx
    xor eax, eax
    lea ecx, [edx+edx*2]
    shl ecx, 4
    add ecx, edx
    lea ecx, [ecx+ecx*2]
    lea ecx, [edi+ecx*4]
    mov cl, byte [ecx]
    cmp cl, 1
    jnz ?_2364
    mov edx, dword [esi+5DH]
    push 18
    push eax
    push 1
    push edx
    call ?_2482
    add esp, 16
    pop edi
    pop esi
    ret
