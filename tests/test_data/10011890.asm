; ---- 10011890 ----
?_2025:
    push esi
    mov esi, dword [esp+8H]
    lea ecx, [esp+8H]
    mov eax, dword [esi+8H]
    push eax
    push 0
    push 0
    push ecx
    call ?_2425
    mov edx, dword [esp+18H]
    add esp, 16
    test edx, edx
    jz ?_2028
    mov ax, word [edx+27H]
    cmp ax, 65535
    jz ?_2028
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    lea ecx, [?_5632+eax*4]
    mov eax, dword [?_5547]
    cmp ecx, eax
    jz ?_2028
    xor ecx, ecx
    push edi
    mov cl, byte [edx]
    mov edi, dword [?_5668]
    add edi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    mov cl, byte [edi+eax*4]
    pop edi
    cmp cl, 29
    jz ?_2026
    mov eax, 4294967294
    pop esi
    ret
?_2026: mov eax, dword [edx+65H]
    test eax, eax
    jnz ?_2027
    mov eax, 4294967293
    pop esi
    ret
?_2027: mov ecx, dword [esi+13H]
    push ecx
    push edx
    call ?_1931
    add esp, 8
    xor edx, edx
    test eax, eax
    setle dl
    dec edx
    pop esi
    and edx, 04H
    add edx, -4
    mov eax, edx
    ret
