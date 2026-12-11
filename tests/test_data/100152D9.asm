; ---- 100152D9 ----
?_2351:
    mov dword [esp+10H], 0
?_2352: push ebx
    call ?_3022
    mov esi, eax
    and eax, 0FFFFH
    add esp, 4
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea ecx, [eax+eax*8]
    shl ecx, 2
    cmp word [?_5632+ecx], -1
    jnz ?_2353
    lea eax, [ebx+ebx*2]
    cdq
    and edx, 03H
    add eax, edx
    sar eax, 2
    mov ebx, eax
    jmp ?_2357
?_2353: cmp byte [?_5633+ecx], 6
    jnc ?_2356
    xor edx, edx
    mov dx, word [?_5636+ecx]
    mov dword [esp+14H], edx
    fild dword [esp+14H]
    fcomp dword [?_5638+ecx]
    fnstsw ax
    test ah, 01H
    jnz ?_2356
    mov al, byte [?_5635+ecx]
    test al, al
    jz ?_2356
    lea eax, [?_5645+ecx]
    xor edi, edi
    mov ecx, 5
?_2354: cmp dword [eax], -1
    jz ?_2355
    inc edi
?_2355: add eax, 4
    dec ecx
    jnz ?_2354
    push 256
    call ?_3022
    mov ecx, dword [esp+edi*4+1CH]
    and eax, 0FFFFH
    add esp, 4
    inc eax
    cmp eax, ecx
    jl ?_2358
    jmp ?_2357
?_2356: mov esi, 65535
?_2357: mov eax, dword [esp+10H]
    inc eax
    cmp eax, 16
    mov dword [esp+10H], eax
    jl ?_2352
?_2358:
    cmp si, -1
    jnz ?_2359
    pop edi
    pop esi
    pop ebp
    xor ax, ax
    pop ebx
    add esp, 32
    ret
