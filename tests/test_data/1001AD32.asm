; ---- 1001AD32 ----
?_3178:
    push ebx
    push esi
    push edi
    push 2
    xor ebx, ebx
    xor edi, edi
    call ?_3610
    xor esi, esi
    pop ecx
    cmp dword [?_5814], esi
    jle ?_3183
?_3179: mov eax, dword [?_5812]
    mov eax, dword [eax+esi*4]
    test eax, eax
    jz ?_3182
    test byte [eax+0CH], 0FFFFFF83H
    jz ?_3182
    push eax
    push esi
    call ?_3368
    mov eax, dword [?_5812]
    pop ecx
    pop ecx
    mov eax, dword [eax+esi*4]
    mov ecx, dword [eax+0CH]
    test cl, 0FFFFFF83H
    jz ?_3181
    cmp dword [esp+10H], 1
    jnz ?_3180
    push eax
    call ?_3171
    cmp eax, -1
    pop ecx
    jz ?_3181
    inc ebx
    jmp ?_3181
?_3180: cmp dword [esp+10H], 0
    jnz ?_3181
    test cl, 02H
    jz ?_3181
    push eax
    call ?_3171
    cmp eax, -1
    pop ecx
    jnz ?_3181
    or edi, eax
?_3181: mov eax, dword [?_5812]
    push dword [eax+esi*4]
    push esi
    call ?_3372
    pop ecx
    pop ecx
?_3182: inc esi
    cmp esi, dword [?_5814]
    jl ?_3179
?_3183: push 2
    call ?_3615
    cmp dword [esp+14H], 1
    pop ecx
    mov eax, ebx
    jz ?_3184
    mov eax, edi
?_3184: pop edi
    pop esi
    pop ebx
    ret
