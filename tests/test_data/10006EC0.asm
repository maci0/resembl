; ---- 10006EC0 ----
?_0712:
    call ?_0713
    mov eax, dword [esp+4H]
    push eax
    lea ecx, [eax+8CH]
    lea edx, [eax+980H]
    mov dword [eax+0B10H], ecx
    lea ecx, [eax+0A74H]
    mov dword [eax+0B28H], ecx
    xor ecx, ecx
    mov dword [eax+0B18H], ?_5179
    mov dword [eax+0B1CH], edx
    mov dword [eax+0B24H], ?_5180
    mov dword [eax+0B30H], ?_5181
    mov word [eax+16B0H], cx
    mov dword [eax+16B4H], ecx
    mov dword [eax+16ACH], 8
    call ?_0714
    pop ecx
    ret
    nop
    nop
    nop
    nop
