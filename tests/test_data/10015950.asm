; ---- 10015950 ----
?_2392:
    sub esp, 520
    push ebx
    push esi
    push edi
    push 1
    push ?_5415
    push 1235
    push ?_5397
    call ?_0267
    push 1
    push ?_5414
    push 1238
    push ?_5397
    call ?_0267
    add esp, 32
    mov edx, ?_5673
    mov eax, ?_5665
    mov ebx, 1000
?_2393: mov ecx, dword [edx-50H]
    lea edi, [eax+0CH]
    mov dword [eax-4H], ecx
    mov ecx, dword [edx]
    mov dword [eax], ebx
    mov dword [eax+4H], ecx
    mov dword [eax+8H], ebx
    add edx, 756
    mov ecx, 2720
    mov esi, ?_5376
    add eax, 10896
    cmp edx, ?_5676
    rep movsd
    jl ?_2393
    push 1
    push ?_5413
    push 1251
    push ?_5397
    call ?_0267
    push ?_5412
    push 51832
    call ?_0640
    add esp, 24
    mov dword [?_5668], eax
    test eax, eax
    jnz ?_2394
    push 1
    push ?_5411
    push 1256
    push ?_5397
    call ?_0267
    add esp, 16
    or eax, 0FFFFFFFFH
    pop edi
    pop esi
    pop ebx
    add esp, 520
    ret
