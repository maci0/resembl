; ---- 100151BC ----
?_2342:
    mov ecx, dword [esp+8H]
    mov edx, dword [?_5372+eax*8]
    mov dword [ecx], edx
    mov eax, dword [?_5373+eax*8]
    mov dword [ecx+4H], eax
    mov eax, 1
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_2343: sub esp, 32
    push ebx
    push ebp
    push esi
    push edi
    xor edi, edi
    mov dword [esp+18H], 96
    mov dword [esp+1CH], 75
    mov dword [esp+20H], 40
    mov dword [esp+24H], 23
    mov dword [esp+28H], 9
    mov dword [esp+2CH], edi
    mov ebx, 768
?_2344: push ebx
    call ?_3022
    mov ebp, eax
    and eax, 0FFFFH
    add esp, 4
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea ecx, [eax+eax*8]
    shl ecx, 2
    cmp word [?_5632+ecx], -1
    jnz ?_2345
    lea eax, [ebx+ebx*2]
    cdq
    and edx, 03H
    add eax, edx
    sar eax, 2
    mov ebx, eax
    jmp ?_2349
?_2345: cmp byte [?_5633+ecx], 6
    jnc ?_2348
    xor eax, eax
    mov ax, word [?_5636+ecx]
    mov dword [esp+10H], eax
    fild dword [esp+10H]
    fcomp dword [?_5638+ecx]
    fnstsw ax
    test ah, 01H
    jnz ?_2348
    mov al, byte [?_5635+ecx]
    test al, al
    jz ?_2348
    lea eax, [?_5645+ecx]
    xor esi, esi
    mov ecx, 5
?_2346: cmp dword [eax], -1
    jz ?_2347
    inc esi
?_2347: add eax, 4
    dec ecx
    jnz ?_2346
    push 256
    call ?_3022
    mov ecx, dword [esp+esi*4+1CH]
    and eax, 0FFFFH
    add esp, 4
    inc eax
    cmp eax, ecx
    jl ?_2350
    jmp ?_2349
?_2348: mov ebp, 65535
?_2349: inc edi
    cmp edi, 16
    jl ?_2344
?_2350:
    cmp bp, -1
    jnz ?_2351
    pop edi
    pop esi
    pop ebp
    xor ax, ax
    pop ebx
    add esp, 32
    ret
