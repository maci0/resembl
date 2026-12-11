; ---- 100208A0 ----
?_4281:
    push ebx
    mov eax, dword [esp+14H]
    or eax, eax
    jnz ?_4282
    mov ecx, dword [esp+10H]
    mov eax, dword [esp+0CH]
    xor edx, edx
    div ecx
    mov eax, dword [esp+8H]
    div ecx
    mov eax, edx
    xor edx, edx
    jmp ?_4286
?_4282: mov ecx, eax
    mov ebx, dword [esp+10H]
    mov edx, dword [esp+0CH]
    mov eax, dword [esp+8H]
?_4283: shr ecx, 1
    rcr ebx, 1
    shr edx, 1
    rcr eax, 1
    or ecx, ecx
    jnz ?_4283
    div ebx
    mov ecx, eax
    mul dword [esp+14H]
    xchg ecx, eax
    mul dword [esp+10H]
    add edx, ecx
    jc ?_4284
    cmp edx, dword [esp+0CH]
    ja ?_4284
    jc ?_4285
    cmp eax, dword [esp+8H]
    jbe ?_4285
?_4284: sub eax, dword [esp+10H]
    sbb edx, dword [esp+14H]
?_4285: sub eax, dword [esp+8H]
    sbb edx, dword [esp+0CH]
    neg edx
    neg eax
    sbb edx, 0
?_4286: pop ebx
    ret 16
