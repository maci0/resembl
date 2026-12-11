; ---- 10011540 ----
?_2000:
    push ecx
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+14H]
    push edi
    lea ecx, [esp+18H]
    mov eax, dword [esi+8H]
    or ebx, 0FFFFFFFFH
    push eax
    push 0
    push 0
    push ecx
    mov ebp, 65535
    call ?_2425
    mov edx, dword [esp+28H]
    add esp, 16
    test edx, edx
    je ?_2007
    mov ax, word [edx+27H]
    cmp ax, bp
    je ?_2007
    and eax, ebp
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    lea ecx, [?_5632+eax*4]
    mov eax, dword [?_5547]
    cmp ecx, eax
    je ?_2007
    xor ecx, ecx
    mov edi, dword [?_5668]
    mov cl, byte [edx]
    add edi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [edi+eax*4], 29
    jz ?_2001
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    pop ecx
    ret
?_2001: mov edi, dword [edx+65H]
    test edi, edi
    jnz ?_2002
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967293
    pop ebx
    pop ecx
    ret
?_2002: mov ecx, dword [esi+0CH]
    push ecx
    push edi
    call ?_1891
    add esp, 8
    test eax, eax
    jnz ?_2003
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967292
    pop ebx
    pop ecx
    ret
?_2003: mov eax, dword [esi+4H]
    cmp eax, -1
    jz ?_2005
    lea edx, [esp+10H]
    push eax
    push edx
    push 0
    push 0
    call ?_2425
    mov eax, dword [esp+20H]
    add esp, 16
    test eax, eax
    jnz ?_2004
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967290
    pop ebx
    pop ecx
    ret
?_2004: mov ebx, dword [esi+4H]
    mov bp, word [eax+50H]
?_2005: mov al, byte [esi+10H]
    mov ecx, dword [esi+0CH]
    push eax
    push ecx
    push edi
    call ?_1900
    add esp, 12
    test eax, eax
    jnz ?_2006
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967289
    pop ebx
    pop ecx
    ret
?_2006: pop edi
    mov word [eax+8H], bp
    pop esi
    mov dword [eax+4H], ebx
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
